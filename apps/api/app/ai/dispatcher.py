from uuid import UUID

from redis.asyncio import Redis

from app.ai.execution import TaskDispatcher


EXECUTION_QUEUE = "ai-workforce:execution-runs"


class RedisTaskDispatcher(TaskDispatcher):
    """Durable queue adapter; policy checks happen before enqueueing."""

    def __init__(self, redis_url: str, queue_name: str = EXECUTION_QUEUE) -> None:
        self._redis = Redis.from_url(redis_url, decode_responses=True)
        self._queue_name = queue_name

    async def enqueue(self, run_id: UUID, organisation_id: UUID) -> None:
        await self._redis.rpush(self._queue_name, f"{organisation_id}:{run_id}")

    async def close(self) -> None:
        await self._redis.aclose()
