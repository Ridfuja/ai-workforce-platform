import asyncio
import logging
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import select

from app.build_generation import safe_project_path, starter_files
from app.build_queue import BUILD_QUEUE
from app.core.config import get_settings
from app.db import SessionFactory
from app.models import AuditEvent, ProjectBrief, ProjectBuild, ProjectFile
from app.skill_storage import SkillPackageStorage

logger = logging.getLogger(__name__)


async def process_build(build_id: UUID) -> None:
    async with SessionFactory() as session:
        build = await session.scalar(select(ProjectBuild).where(ProjectBuild.id == build_id).with_for_update())
        if not build or build.status != "queued":
            return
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
            build = await session.get(ProjectBuild, build_id)
            if not build:
                return
            brief = await session.get(ProjectBrief, build.brief_id)
            if not brief:
                raise ValueError("Build brief is unavailable")
            storage = SkillPackageStorage()
            for generated in starter_files(brief):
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
            build.status = "ready"
            session.add(AuditEvent(
                organisation_id=build.organisation_id,
                actor_user_id=build.created_by_user_id,
                event_type="project.build.scaffold_ready",
                resource_type="project_build",
                resource_id=str(build.id),
            ))
            await session.commit()
    except Exception as error:
        logger.exception("Project build failed", extra={"build_id": str(build_id)})
        async with SessionFactory() as session:
            build = await session.get(ProjectBuild, build_id)
            if build:
                build.status = "failed"
                build.error_message = type(error).__name__
                session.add(AuditEvent(
                    organisation_id=build.organisation_id,
                    actor_user_id=build.created_by_user_id,
                    event_type="project.build.failed",
                    resource_type="project_build",
                    resource_id=str(build.id),
                ))
                await session.commit()


async def run() -> None:
    settings = get_settings()
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        while True:
            item = await redis.blpop(BUILD_QUEUE, timeout=5)
            if item is not None:
                await process_build(UUID(item[1]))
    finally:
        await redis.aclose()


if __name__ == "__main__":
    asyncio.run(run())
