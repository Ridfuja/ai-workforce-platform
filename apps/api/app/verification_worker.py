"""Durable project-build verification consumer.

The worker owns the state transition and audit trail. Actual execution is
injected so the API/worker process never runs untrusted project commands in
its own environment. Production must provide a separately provisioned,
pinned sandbox runner.
"""

import asyncio
import logging
from contextlib import suppress
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.build_queue import (
    BUILD_VERIFY_QUEUE,
    QUEUE_LEASE_SECONDS,
    queue_lease_key,
    queue_processing_key,
    recover_queue_leases,
)
from app.core.config import get_settings
from app.db import SessionFactory
from app.models import AuditEvent, BuildVerification, ProjectBuild, ProjectFile
from app.sandbox import HttpSandboxExecutor, SandboxPolicyError, create_sandbox_request
from app.worker_health import heartbeat_loop, new_worker_id

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VerificationResult:
    exit_code: int
    output: str = ""


VerificationRunner = Callable[[BuildVerification, ProjectBuild], Awaitable[VerificationResult]]


async def unconfigured_runner(_verification: BuildVerification, _build: ProjectBuild) -> VerificationResult:
    raise SandboxPolicyError("A dedicated sandbox runner is not configured")


async def configured_runner(verification: BuildVerification, build: ProjectBuild) -> VerificationResult:
    settings = get_settings()
    if not settings.sandbox_executor_url or not settings.sandbox_executor_token:
        return await unconfigured_runner(verification, build)
    command = tuple(item for item in verification.command if isinstance(item, str))
    async with SessionFactory() as session:
        session.info["organisation_id"] = verification.organisation_id
        files = list(await session.scalars(select(ProjectFile).where(
            ProjectFile.build_id == build.id,
            ProjectFile.organisation_id == verification.organisation_id,
        ).order_by(ProjectFile.path)))
    artifact_manifest = tuple({
        "path": project_file.path,
        "storage_key": project_file.storage_key,
        "size_bytes": project_file.size_bytes,
        "sha256": project_file.sha256,
        "content_type": project_file.content_type,
    } for project_file in files)
    request = create_sandbox_request(
        organisation_id=verification.organisation_id,
        project_id=build.project_id,
        build_id=build.id,
        command=command,
        artifact_manifest=artifact_manifest,
    )
    result = await HttpSandboxExecutor(
        settings.sandbox_executor_url,
        settings.sandbox_executor_token.get_secret_value(),
    ).run(request)
    return VerificationResult(exit_code=result.exit_code, output=result.output)


async def process_verification(
    verification_id: UUID,
    organisation_id: UUID,
    runner: VerificationRunner = unconfigured_runner,
) -> None:
    async with SessionFactory() as session:
        session.info["organisation_id"] = organisation_id
        verification = await session.scalar(select(BuildVerification).where(
            BuildVerification.id == verification_id,
            BuildVerification.organisation_id == organisation_id,
        ).with_for_update())
        if verification is None or verification.status != "queued":
            return
        build = await session.scalar(select(ProjectBuild).where(
            ProjectBuild.id == verification.build_id,
            ProjectBuild.organisation_id == organisation_id,
        ))
        if build is None:
            verification.status = "failed"
            verification.error_category = "build_not_found"
            verification.completed_at = datetime.now(timezone.utc)
            await session.commit()
            return
        verification.status = "running"
        verification.started_at = datetime.now(timezone.utc)
        session.add(AuditEvent(
            organisation_id=organisation_id,
            actor_user_id=verification.created_by_user_id,
            event_type="project.build.verification_started",
            resource_type="build_verification",
            resource_id=str(verification.id),
        ))
        await session.commit()

    try:
        result = await runner(verification, build)
        async with SessionFactory() as session:
            session.info["organisation_id"] = organisation_id
            current = await session.scalar(select(BuildVerification).where(
                BuildVerification.id == verification_id,
                BuildVerification.organisation_id == organisation_id,
            ).with_for_update())
            if current is None:
                return
            current.exit_code = result.exit_code
            current.output = result.output[:1_000_000]
            current.status = "passed" if result.exit_code == 0 else "failed"
            current.error_category = None if result.exit_code == 0 else "command_failed"
            current.completed_at = datetime.now(timezone.utc)
            session.add(AuditEvent(
                organisation_id=organisation_id,
                actor_user_id=current.created_by_user_id,
                event_type="project.build.verification_passed" if result.exit_code == 0 else "project.build.verification_failed",
                resource_type="build_verification",
                resource_id=str(current.id),
            ))
            await session.commit()
    except Exception as error:
        logger.exception("Project build verification failed", extra={"verification_id": str(verification_id)})
        async with SessionFactory() as session:
            session.info["organisation_id"] = organisation_id
            current = await session.scalar(select(BuildVerification).where(
                BuildVerification.id == verification_id,
                BuildVerification.organisation_id == organisation_id,
            ).with_for_update())
            if current is None:
                return
            current.status = "failed"
            current.error_category = type(error).__name__[:80]
            current.output = "Sandbox verification did not execute."
            current.completed_at = datetime.now(timezone.utc)
            session.add(AuditEvent(
                organisation_id=organisation_id,
                actor_user_id=current.created_by_user_id,
                event_type="project.build.verification_failed",
                resource_type="build_verification",
                resource_id=str(current.id),
            ))
            await session.commit()


async def run() -> None:
    settings = get_settings()
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    worker_id = new_worker_id()
    heartbeat = asyncio.create_task(heartbeat_loop(redis, "verification", worker_id))
    processing_queue = queue_processing_key(BUILD_VERIFY_QUEUE)
    try:
        await recover_queue_leases(redis, BUILD_VERIFY_QUEUE)
        while True:
            item = await redis.brpoplpush(BUILD_VERIFY_QUEUE, processing_queue, timeout=5)
            if item is None:
                continue
            lease_key = queue_lease_key(BUILD_VERIFY_QUEUE, item)
            if not await redis.set(lease_key, "1", ex=QUEUE_LEASE_SECONDS, nx=True):
                await redis.lrem(processing_queue, 1, item)
                continue
            async def renew_lease() -> None:
                while True:
                    await asyncio.sleep(QUEUE_LEASE_SECONDS // 3)
                    await redis.expire(lease_key, QUEUE_LEASE_SECONDS)

            lease_renewal = asyncio.create_task(renew_lease())
            try:
                organisation_text, verification_text = item.split(":", 1)
                await process_verification(UUID(verification_text), UUID(organisation_text), configured_runner)
            except (ValueError, TypeError):
                logger.warning("Ignoring malformed build verification queue item")
            finally:
                lease_renewal.cancel()
                with suppress(asyncio.CancelledError):
                    await lease_renewal
                await redis.delete(lease_key)
                await redis.lrem(processing_queue, 1, item)
    finally:
        heartbeat.cancel()
        with suppress(asyncio.CancelledError):
            await heartbeat
        await redis.aclose()


if __name__ == "__main__":
    asyncio.run(run())
