import asyncio
from contextlib import suppress
import logging
from datetime import datetime, timezone
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import select

from app.ai.gateway import ModelGateway
from app.ai.openai_provider import OpenAIProvider
from app.build_generation import BuildGenerationError, ProjectGenerationService, safe_project_path
from app.build_queue import BUILD_LEASE_SECONDS, BUILD_PROCESSING_QUEUE, BUILD_QUEUE, build_lease_key, recover_build_leases
from app.core.config import get_settings
from app.db import SessionFactory
from app.models import AuditEvent, ProjectBrief, ProjectBuild, ProjectFile
from app.skill_storage import SkillPackageStorage
from app.worker_health import heartbeat_loop, new_worker_id

logger = logging.getLogger(__name__)


def configured_gateway() -> ModelGateway | None:
    settings = get_settings()
    if not settings.openai_api_key:
        return None
    return ModelGateway({
        "openai": OpenAIProvider(
            settings.openai_api_key.get_secret_value(),
            settings.openai_base_url,
            settings.openai_timeout_seconds,
            settings.openai_max_retries,
        )
    })


def configured_generation_service() -> ProjectGenerationService:
    settings = get_settings()
    gateway = configured_gateway()
    if gateway is None:
        raise BuildGenerationError("AI model provider is not configured")
    return ProjectGenerationService(gateway, "openai", settings.openai_model_key)


async def process_build(build_id: UUID, organisation_id: UUID | None = None) -> bool:
    async with SessionFactory() as session:
        if organisation_id is None:
            logger.error("Ignoring build queue item without organisation context", extra={"build_id": str(build_id)})
            return False
        session.info["organisation_id"] = organisation_id
        build = await session.scalar(select(ProjectBuild).where(
            ProjectBuild.id == build_id,
            ProjectBuild.organisation_id == organisation_id,
        ).with_for_update())
        if not build or build.status != "queued":
            return False
        if build.cancel_requested_at is not None:
            build.status = "cancelled"
            build.completed_at = datetime.now(timezone.utc)
            session.add(AuditEvent(
                organisation_id=organisation_id,
                actor_user_id=build.created_by_user_id,
                event_type="project.build.cancelled",
                resource_type="project_build",
                resource_id=str(build.id),
            ))
            await session.commit()
            return False
        build.attempt_count += 1
        build.started_at = datetime.now(timezone.utc)
        build.progress_percent = 10
        build.status = "generating"
        session.add(AuditEvent(
            organisation_id=build.organisation_id,
            actor_user_id=build.created_by_user_id,
            event_type="project.build.generating",
            resource_type="project_build",
            resource_id=str(build.id),
        ))
        await session.commit()

    try:
        async with SessionFactory() as session:
            session.info["organisation_id"] = organisation_id
            build = await session.scalar(select(ProjectBuild).where(
                ProjectBuild.id == build_id,
                ProjectBuild.organisation_id == organisation_id,
            ))
            if not build:
                return False
            brief = await session.scalar(select(ProjectBrief).where(
                ProjectBrief.id == build.brief_id,
                ProjectBrief.organisation_id == organisation_id,
            ))
            if not brief:
                raise ValueError("Build brief is unavailable")
            if build.cancel_requested_at is not None:
                build.status = "cancelled"
                build.completed_at = datetime.now(timezone.utc)
                session.add(AuditEvent(
                    organisation_id=organisation_id,
                    actor_user_id=build.created_by_user_id,
                    event_type="project.build.cancelled",
                    resource_type="project_build",
                    resource_id=str(build.id),
                ))
                await session.commit()
                return False
            storage = SkillPackageStorage()
            generation_service = configured_generation_service()
            generated_files = await generation_service.generate(brief, build.organisation_id)
            settings = get_settings()
            build.provider_key = "openai"
            build.model_key = settings.openai_model_key
            event_type = "project.build.generated"
            for generated in generated_files:
                path = safe_project_path(generated.path)
                storage_key = f"projects/{build.organisation_id}/{build.project_id}/{build.id}/{path}"
                storage.put(storage_key, generated.content, generated.content_type)
                session.add(ProjectFile(
                    organisation_id=build.organisation_id,
                    build_id=build.id,
                    path=path,
                    storage_key=storage_key,
                    content_type=generated.content_type,
                    size_bytes=len(generated.content),
                    sha256=generated.sha256,
                ))
            if build.cancel_requested_at is not None:
                build.status = "cancelled"
                build.completed_at = datetime.now(timezone.utc)
                session.add(AuditEvent(
                    organisation_id=organisation_id,
                    actor_user_id=build.created_by_user_id,
                    event_type="project.build.cancelled",
                    resource_type="project_build",
                    resource_id=str(build.id),
                ))
                await session.commit()
                return False
            build.status = "ready"
            build.progress_percent = 100
            build.completed_at = datetime.now(timezone.utc)
            session.add(AuditEvent(
                organisation_id=build.organisation_id,
                actor_user_id=build.created_by_user_id,
                event_type=event_type,
                resource_type="project_build",
                resource_id=str(build.id),
            ))
            await session.commit()
            return False
    except Exception as error:
        logger.exception("Project build failed", extra={"build_id": str(build_id)})
        async with SessionFactory() as session:
            session.info["organisation_id"] = organisation_id
            build = await session.scalar(select(ProjectBuild).where(
                ProjectBuild.id == build_id,
                ProjectBuild.organisation_id == organisation_id,
            ))
            if build:
                should_retry = build.attempt_count < build.max_attempts and build.cancel_requested_at is None
                build.status = "queued" if should_retry else "failed"
                build.error_message = type(error).__name__
                if not should_retry:
                    build.completed_at = datetime.now(timezone.utc)
                session.add(AuditEvent(
                    organisation_id=build.organisation_id,
                    actor_user_id=build.created_by_user_id,
                    event_type="project.build.failed",
                    resource_type="project_build",
                    resource_id=str(build.id),
                ))
                if should_retry:
                    session.add(AuditEvent(
                        organisation_id=build.organisation_id,
                        actor_user_id=build.created_by_user_id,
                        event_type="project.build.retry_scheduled",
                        resource_type="project_build",
                        resource_id=str(build.id),
                    ))
                await session.commit()
                return should_retry
        return False


async def run() -> None:
    settings = get_settings()
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    worker_id = new_worker_id()
    heartbeat_task = asyncio.create_task(heartbeat_loop(redis, "build", worker_id))
    try:
        await recover_build_leases(redis)
        while True:
            item = await redis.brpoplpush(BUILD_QUEUE, BUILD_PROCESSING_QUEUE, timeout=5)
            if item is not None:
                lease_key = build_lease_key(item)
                if not await redis.set(lease_key, "1", ex=BUILD_LEASE_SECONDS, nx=True):
                    await redis.rpush(BUILD_QUEUE, item)
                    await redis.lrem(BUILD_PROCESSING_QUEUE, 1, item)
                    continue

                async def renew_lease() -> None:
                    while True:
                        await asyncio.sleep(BUILD_LEASE_SECONDS // 3)
                        await redis.expire(lease_key, BUILD_LEASE_SECONDS)

                lease_renewal_task = asyncio.create_task(renew_lease())
                try:
                    organisation_text, build_text = item.split(":", 1)
                    retry = await process_build(UUID(build_text), UUID(organisation_text))
                    if retry:
                        await redis.rpush(BUILD_QUEUE, item)
                except (ValueError, TypeError):
                    logger.warning("Ignoring malformed build queue item")
                finally:
                    lease_renewal_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await lease_renewal_task
                    await redis.delete(lease_key)
                    await redis.lrem(BUILD_PROCESSING_QUEUE, 1, item)
    finally:
        heartbeat_task.cancel()
        with suppress(asyncio.CancelledError):
            await heartbeat_task
        await redis.aclose()


if __name__ == "__main__":
    asyncio.run(run())
