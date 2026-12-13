from collections.abc import Awaitable, Callable
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.dispatcher import EXECUTION_QUEUE
from app.models import ExecutionEvent, ExecutionRun


StepExecutor = Callable[[UUID, AsyncSession], Awaitable[None]]


class ExecutionWorker:
    """Restartable queue consumer with explicit step-executor injection."""

    def __init__(self, redis: Redis, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._redis = redis
        self._session_factory = session_factory

    async def run_once(self, execute: StepExecutor) -> bool:
        item = await self._redis.blpop(EXECUTION_QUEUE, timeout=1)
        if item is None:
            return False
        _, raw_run_id = item
        run_id = UUID(raw_run_id)
        async with self._session_factory() as session:
            run = await session.scalar(select(ExecutionRun).where(ExecutionRun.id == run_id).with_for_update())
            if run is None or run.status not in {"queued", "failed"}:
                return True
            run.status = "running"
            run.attempt += 1
            session.add(
                ExecutionEvent(
                    organisation_id=run.organisation_id,
                    run_id=run.id,
                    event_type="execution.started",
                    payload={"attempt": run.attempt},
                )
            )
            await session.commit()
            try:
                await execute(run.id, session)
            except Exception as error:
                run.status = "failed"
                run.error_message = type(error).__name__
                session.add(
                    ExecutionEvent(
                        organisation_id=run.organisation_id,
                        run_id=run.id,
                        event_type="execution.failed",
                        payload={"error": type(error).__name__},
                    )
                )
                await session.commit()
                raise
        return True
