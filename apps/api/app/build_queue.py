from uuid import UUID

from redis.asyncio import Redis

BUILD_QUEUE = "ai-workforce:project-builds"


class BuildDispatcher:
    def __init__(self, redis_url: str, queue_name: str = BUILD_QUEUE) -> None:
        self._redis = Redis.from_url(redis_url, decode_responses=True)
        self._queue_name = queue_name

    async def enqueue(self, build_id: UUID) -> None:
        await self._redis.rpush(self._queue_name, str(build_id))

    async def close(self) -> None:
        await self._redis.aclose()
