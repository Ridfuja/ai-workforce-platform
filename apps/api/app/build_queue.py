from uuid import UUID

from redis.asyncio import Redis

BUILD_QUEUE = "ai-workforce:project-builds"
BUILD_PROCESSING_QUEUE = "ai-workforce:project-builds:processing"
BUILD_LEASE_PREFIX = "ai-workforce:project-builds:lease:"
BUILD_LEASE_SECONDS = 300
BUILD_VERIFY_QUEUE = "ai-workforce:build-verifications"
DEPLOYMENT_QUEUE = "ai-workforce:deployments"
DEPLOYMENT_ROLLBACK_QUEUE = "ai-workforce:deployment-rollbacks"
QUEUE_LEASE_SECONDS = 300


class BuildDispatcher:
    def __init__(self, redis_url: str, queue_name: str = BUILD_QUEUE) -> None:
        self._redis = Redis.from_url(redis_url, decode_responses=True)
        self._queue_name = queue_name

    async def enqueue(self, resource_id: UUID, organisation_id: UUID | None = None) -> None:
        payload = str(resource_id) if organisation_id is None else f"{organisation_id}:{resource_id}"
        await self._redis.rpush(self._queue_name, payload)

    async def close(self) -> None:
        await self._redis.aclose()


async def recover_build_leases(redis: Redis) -> None:
    """Requeue work left in the processing list after a worker interruption."""
    pending = await redis.lrange(BUILD_PROCESSING_QUEUE, 0, -1)
    for payload in pending:
        if not await redis.exists(build_lease_key(payload)):
            await redis.rpush(BUILD_QUEUE, payload)
            await redis.lrem(BUILD_PROCESSING_QUEUE, 1, payload)


def queue_processing_key(queue_name: str) -> str:
    return f"{queue_name}:processing"


def queue_lease_key(queue_name: str, payload: str) -> str:
    return f"{queue_name}:lease:{payload}"


async def recover_queue_leases(redis: Redis, queue_name: str) -> None:
    """Requeue queue items left behind after a verification/deployment crash."""
    processing = queue_processing_key(queue_name)
    pending = await redis.lrange(processing, 0, -1)
    for payload in pending:
        if not await redis.exists(queue_lease_key(queue_name, payload)):
            await redis.rpush(queue_name, payload)
            await redis.lrem(processing, 1, payload)


def build_lease_key(payload: str) -> str:
    return f"{BUILD_LEASE_PREFIX}{payload}"


class VerificationDispatcher(BuildDispatcher):
    def __init__(self, redis_url: str) -> None:
        super().__init__(redis_url, BUILD_VERIFY_QUEUE)


class DeploymentDispatcher(BuildDispatcher):
    def __init__(self, redis_url: str) -> None:
        super().__init__(redis_url, DEPLOYMENT_QUEUE)


class DeploymentRollbackDispatcher(BuildDispatcher):
    def __init__(self, redis_url: str) -> None:
        super().__init__(redis_url, DEPLOYMENT_ROLLBACK_QUEUE)
