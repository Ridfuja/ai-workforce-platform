"""Durable deployment lifecycle consumer.

Deployment execution is deliberately delegated to a provider adapter. Until
one is configured, jobs transition to a visible failure state rather than
claiming that a preview or production deployment exists.
"""

import asyncio
import logging
from contextlib import suppress
from datetime import datetime, timezone
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import select

from app.build_queue import (
    DEPLOYMENT_QUEUE,
    DEPLOYMENT_ROLLBACK_QUEUE,
    QUEUE_LEASE_SECONDS,
    queue_lease_key,
    queue_processing_key,
    recover_queue_leases,
)
from app.core.config import get_settings
from app.db import SessionFactory
from app.deployment_provider import (
    DeploymentProvider,
    DeploymentRequest,
    DeploymentResult,
    HttpDeploymentProvider,
    UnconfiguredDeploymentProvider,
)
from app.models import AuditEvent, ProjectDeployment
from app.sandbox import SandboxPolicyError
from app.worker_health import heartbeat_loop, new_worker_id

logger = logging.getLogger(__name__)


async def wait_for_active_deployment(
    provider: DeploymentProvider,
    deployment_id: UUID,
    initial_result: DeploymentResult,
    *,
    attempts: int = 3,
    delay_seconds: float = 1.0,
) -> DeploymentResult:
    """Poll provider state before exposing a deployment as active."""
    for attempt in range(max(1, attempts)):
        state = await provider.status(deployment_id)
        if state.state == "active":
            return DeploymentResult(
                provider_key=initial_result.provider_key,
                url=state.url or initial_result.url,
            )
        if state.state in {"failed", "rolled_back"}:
            raise SandboxPolicyError(f"Deployment provider reported {state.state}")
        if attempt + 1 < max(1, attempts):
            await asyncio.sleep(delay_seconds)
    raise SandboxPolicyError("Deployment provider did not become active in time")


def configured_provider() -> DeploymentProvider:
    settings = get_settings()
    if settings.deployment_provider_url and settings.deployment_provider_token and settings.deployment_provider_key:
        return HttpDeploymentProvider(
            settings.deployment_provider_url,
            settings.deployment_provider_token.get_secret_value(),
            settings.deployment_provider_key,
            require_https=settings.app_env.lower() == "production",
        )
    return UnconfiguredDeploymentProvider()


async def process_deployment(
    deployment_id: UUID,
    organisation_id: UUID,
    provider: DeploymentProvider = UnconfiguredDeploymentProvider(),
) -> None:
    async with SessionFactory() as session:
        session.info["organisation_id"] = organisation_id
        deployment = await session.scalar(select(ProjectDeployment).where(
            ProjectDeployment.id == deployment_id,
            ProjectDeployment.organisation_id == organisation_id,
        ).with_for_update())
        if deployment is None or deployment.status != "queued":
            return
        if deployment.environment == "production" and deployment.approved_by_user_id is None:
            return
        project_id = deployment.project_id
        build_id = deployment.build_id
        environment = deployment.environment
        actor_user_id = deployment.approved_by_user_id or deployment.requested_by_user_id
        deployment.status = "deploying"
        session.add(AuditEvent(
            organisation_id=organisation_id,
            actor_user_id=actor_user_id,
            event_type="project.deployment.started",
            resource_type="project_deployment",
            resource_id=str(deployment.id),
        ))
        await session.commit()

    try:
        result = await provider.deploy(DeploymentRequest(
            organisation_id=organisation_id,
            project_id=project_id,
            build_id=build_id,
            environment=environment,
        ))
        result = await wait_for_active_deployment(provider, deployment_id, result)
    except Exception as error:
        async with SessionFactory() as session:
            session.info["organisation_id"] = organisation_id
            current = await session.scalar(select(ProjectDeployment).where(
                ProjectDeployment.id == deployment_id,
                ProjectDeployment.organisation_id == organisation_id,
                ProjectDeployment.status == "deploying",
            ).with_for_update())
            if current is None:
                return
            current.status = "failed"
            current.error_category = type(error).__name__[:80]
            session.add(AuditEvent(
                organisation_id=organisation_id,
                actor_user_id=actor_user_id,
                event_type="project.deployment.failed",
                resource_type="project_deployment",
                resource_id=str(deployment_id),
            ))
            await session.commit()
        return

    async with SessionFactory() as session:
        session.info["organisation_id"] = organisation_id
        current = await session.scalar(select(ProjectDeployment).where(
            ProjectDeployment.id == deployment_id,
            ProjectDeployment.organisation_id == organisation_id,
            ProjectDeployment.status == "deploying",
        ).with_for_update())
        if current is None:
            return
        current.status = "active"
        current.provider_key = result.provider_key
        current.url = result.url
        current.deployed_at = datetime.now(timezone.utc)
        session.add(AuditEvent(
            organisation_id=organisation_id,
            actor_user_id=actor_user_id,
            event_type="project.deployment.active",
            resource_type="project_deployment",
            resource_id=str(deployment_id),
        ))
        await session.commit()


async def process_rollback(deployment_id: UUID, organisation_id: UUID, provider: DeploymentProvider) -> None:
    async with SessionFactory() as session:
        session.info["organisation_id"] = organisation_id
        deployment = await session.scalar(select(ProjectDeployment).where(
            ProjectDeployment.id == deployment_id,
            ProjectDeployment.organisation_id == organisation_id,
            ProjectDeployment.status == "rolling_back",
        ).with_for_update())
        if deployment is None:
            return
        actor_user_id = deployment.approved_by_user_id or deployment.requested_by_user_id
    try:
        await provider.rollback(deployment_id)
    except Exception as error:
        async with SessionFactory() as session:
            session.info["organisation_id"] = organisation_id
            current = await session.scalar(select(ProjectDeployment).where(
                ProjectDeployment.id == deployment_id,
                ProjectDeployment.organisation_id == organisation_id,
                ProjectDeployment.status == "rolling_back",
            ).with_for_update())
            if current is None:
                return
            current.status = "active"
            current.error_category = type(error).__name__[:80]
            session.add(AuditEvent(
                organisation_id=organisation_id,
                actor_user_id=actor_user_id,
                event_type="project.deployment.rollback_failed",
                resource_type="project_deployment",
                resource_id=str(deployment_id),
            ))
            await session.commit()
        return

    async with SessionFactory() as session:
        session.info["organisation_id"] = organisation_id
        current = await session.scalar(select(ProjectDeployment).where(
            ProjectDeployment.id == deployment_id,
            ProjectDeployment.organisation_id == organisation_id,
            ProjectDeployment.status == "rolling_back",
        ).with_for_update())
        if current is None:
            return
        current.status = "rolled_back"
        current.rolled_back_at = datetime.now(timezone.utc)
        current.error_category = None
        session.add(AuditEvent(
            organisation_id=organisation_id,
            actor_user_id=actor_user_id,
            event_type="project.deployment.rolled_back",
            resource_type="project_deployment",
            resource_id=str(deployment_id),
        ))
        await session.commit()


async def run() -> None:
    settings = get_settings()
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    worker_id = new_worker_id()
    heartbeat = asyncio.create_task(heartbeat_loop(redis, "deployment", worker_id))

    async def consume(queue_name: str) -> None:
        processing_queue = queue_processing_key(queue_name)
        await recover_queue_leases(redis, queue_name)
        while True:
            item = await redis.brpoplpush(queue_name, processing_queue, timeout=5)
            if item is None:
                continue
            lease_key = queue_lease_key(queue_name, item)
            if not await redis.set(lease_key, "1", ex=QUEUE_LEASE_SECONDS, nx=True):
                await redis.lrem(processing_queue, 1, item)
                continue
            async def renew_lease() -> None:
                while True:
                    await asyncio.sleep(QUEUE_LEASE_SECONDS // 3)
                    await redis.expire(lease_key, QUEUE_LEASE_SECONDS)

            lease_renewal = asyncio.create_task(renew_lease())
            try:
                organisation_text, deployment_text = item.split(":", 1)
                provider = configured_provider()
                if queue_name == DEPLOYMENT_ROLLBACK_QUEUE:
                    await process_rollback(UUID(deployment_text), UUID(organisation_text), provider)
                else:
                    await process_deployment(UUID(deployment_text), UUID(organisation_text), provider)
            except (ValueError, TypeError):
                logger.warning("Ignoring malformed deployment queue item")
            finally:
                lease_renewal.cancel()
                with suppress(asyncio.CancelledError):
                    await lease_renewal
                await redis.delete(lease_key)
                await redis.lrem(processing_queue, 1, item)

    consumers = [asyncio.create_task(consume(queue)) for queue in (DEPLOYMENT_QUEUE, DEPLOYMENT_ROLLBACK_QUEUE)]
    try:
        await asyncio.gather(*consumers)
    finally:
        for consumer in consumers:
            consumer.cancel()
        await asyncio.gather(*consumers, return_exceptions=True)
        heartbeat.cancel()
        with suppress(asyncio.CancelledError):
            await heartbeat
        await redis.aclose()


if __name__ == "__main__":
    asyncio.run(run())
