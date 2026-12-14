import pytest

from app.build_queue import (
    BUILD_PROCESSING_QUEUE,
    BUILD_QUEUE,
    queue_lease_key,
    queue_processing_key,
    build_lease_key,
    recover_build_leases,
    recover_queue_leases,
)


class FakeRedis:
    def __init__(self, processing: list[str], leases: set[str]) -> None:
        self.lists = {BUILD_PROCESSING_QUEUE: processing[:], BUILD_QUEUE: []}
        self.leases = leases

    async def lrange(self, key: str, _start: int, _end: int) -> list[str]:
        return self.lists[key][:]

    async def exists(self, key: str) -> bool:
        return key in self.leases

    async def rpush(self, key: str, value: str) -> None:
        self.lists[key].append(value)

    async def lrem(self, key: str, _count: int, value: str) -> None:
        if value in self.lists[key]:
            self.lists[key].remove(value)


@pytest.mark.asyncio
async def test_recovery_requeues_only_expired_processing_items() -> None:
    stale = "org:build-stale"
    active = "org:build-active"
    redis = FakeRedis([stale, active], {build_lease_key(active)})

    await recover_build_leases(redis)

    assert redis.lists[BUILD_QUEUE] == [stale]
    assert redis.lists[BUILD_PROCESSING_QUEUE] == [active]


@pytest.mark.asyncio
async def test_recovery_requeues_expired_secondary_queue_items() -> None:
    queue = "ai-workforce:test-queue"
    stale = "org:stale"
    active = "org:active"
    redis = FakeRedis([stale, active], {queue_lease_key(queue, active)})
    redis.lists[queue_processing_key(queue)] = [stale, active]
    redis.lists[queue] = []

    await recover_queue_leases(redis, queue)

    assert redis.lists[queue] == [stale]
    assert redis.lists[queue_processing_key(queue)] == [active]
