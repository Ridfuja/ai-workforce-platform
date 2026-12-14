"""Short-lived Redis liveness markers for durable workers."""

import asyncio
import logging
from uuid import uuid4

from redis.asyncio import Redis

logger = logging.getLogger(__name__)
HEARTBEAT_TTL_SECONDS = 30
HEARTBEAT_INTERVAL_SECONDS = 10
HEARTBEAT_PREFIX = "ai-workforce:worker-heartbeat:"


def heartbeat_key(worker_name: str, worker_id: str) -> str:
    return f"{HEARTBEAT_PREFIX}{worker_name}:{worker_id}"


async def heartbeat_once(redis: Redis, worker_name: str, worker_id: str) -> None:
    await redis.set(
        heartbeat_key(worker_name, worker_id),
        "alive",
        ex=HEARTBEAT_TTL_SECONDS,
    )


async def heartbeat_loop(redis: Redis, worker_name: str, worker_id: str) -> None:
    while True:
        try:
            await heartbeat_once(redis, worker_name, worker_id)
        except Exception:
            logger.warning("Worker heartbeat update failed", extra={"worker": worker_name})
        await asyncio.sleep(HEARTBEAT_INTERVAL_SECONDS)


def new_worker_id() -> str:
    return uuid4().hex


async def live_worker_names(redis: Redis) -> set[str]:
    names: set[str] = set()
    async for key in redis.scan_iter(match=f"{HEARTBEAT_PREFIX}*"):
        parts = str(key).split(":")
        if len(parts) == 4 and parts[:2] == ["ai-workforce", "worker-heartbeat"]:
            names.add(parts[2])
    return names
