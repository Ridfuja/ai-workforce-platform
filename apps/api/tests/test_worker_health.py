import asyncio

import pytest

from app.worker_health import HEARTBEAT_TTL_SECONDS, heartbeat_key, heartbeat_once, live_worker_names, new_worker_id


class FakeRedis:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, int]] = []

    async def set(self, key: str, value: str, *, ex: int) -> None:
        self.calls.append((key, value, ex))

    async def scan_iter(self, *, match: str):
        del match
        for key, _, _ in self.calls:
            yield key


def test_worker_ids_are_unique_and_keys_are_namespaced() -> None:
    first = new_worker_id()
    second = new_worker_id()

    assert first != second
    assert heartbeat_key("build", first).startswith("ai-workforce:worker-heartbeat:build:")


@pytest.mark.asyncio
async def test_heartbeat_sets_a_short_lived_marker() -> None:
    redis = FakeRedis()

    await heartbeat_once(redis, "verification", "worker-1")

    assert redis.calls == [
        (heartbeat_key("verification", "worker-1"), "alive", HEARTBEAT_TTL_SECONDS)
    ]


@pytest.mark.asyncio
async def test_live_worker_names_reads_only_valid_heartbeat_keys() -> None:
    redis = FakeRedis()
    await heartbeat_once(redis, "build", "worker-1")
    await heartbeat_once(redis, "deployment", "worker-2")

    assert await live_worker_names(redis) == {"build", "deployment"}
