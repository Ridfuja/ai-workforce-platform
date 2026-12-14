from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.dispatcher import EXECUTION_QUEUE
from app.models import ExecutionEvent, ExecutionRun


StepExecutor = Callable[[UUID, AsyncSession], Awaitable[None]]


class ExecutionWorker:
    """Restartable queue consumer with explicit step-executor injection."""

    def __init__(
        self,
        redis: Redis,
        session_factory: async_sessionmaker[AsyncSession],
        worker_id: str = "execution-worker",
        max_attempts: int = 3,
    ) -> None:
        self._redis = redis
        self._session_factory = session_factory
        self._worker_id = worker_id
        self._max_attempts = max(1, max_attempts)

    async def run_once(self, execute: StepExecutor) -> bool:
        item = await self._redis.blpop(EXECUTION_QUEUE, timeout=1)
        if item is None:
            return False
        _, raw_payload = item
        try:
            organisation_text, run_text = raw_payload.split(":", 1)
            organisation_id = UUID(organisation_text)
            run_id = UUID(run_text)
        except (ValueError, TypeError):
            return True
        async with self._session_factory() as session:
            session.info["organisation_id"] = organisation_id
            run = await session.scalar(
                select(ExecutionRun)
                .where(ExecutionRun.id == run_id, ExecutionRun.organisation_id == organisation_id)
                .with_for_update()
            )
            if run is None or run.status not in {"queued", "failed"}:
                return True
            run.status = "running"
            run.attempt += 1
            run.worker_id = self._worker_id
            run.started_at = datetime.now(timezone.utc)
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
                run.status = "completed"
                run.completed_at = datetime.now(timezone.utc)
                run.error_message = None
                session.add(
                    ExecutionEvent(
                        organisation_id=run.organisation_id,
                        run_id=run.id,
                        event_type="execution.completed",
                        payload={"attempt": run.attempt},
                    )
                )
                await session.commit()
            except Exception as error:
                run.error_message = type(error).__name__
                terminal = run.attempt >= self._max_attempts
                run.status = "failed" if terminal else "queued"
                if terminal:
                    run.completed_at = datetime.now(timezone.utc)
                session.add(
                    ExecutionEvent(
                        organisation_id=run.organisation_id,
                        run_id=run.id,
                        event_type="execution.failed" if terminal else "execution.retrying",
                        payload={"error": type(error).__name__, "attempt": run.attempt},
                    )
                )
                await session.commit()
                if not terminal:
                    await self._redis.rpush(EXECUTION_QUEUE, f"{organisation_id}:{run_id}")
        return True
