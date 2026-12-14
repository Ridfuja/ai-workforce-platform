from typing import Protocol
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Approval, ExecutionEvent, ExecutionRun, Plan, PlanStep, Tool, ToolPermission


class ExecutionPolicyError(ValueError):
    """Raised when a plan cannot cross the execution policy boundary."""


class TaskDispatcher(Protocol):
    async def enqueue(self, run_id: UUID, organisation_id: UUID) -> None:
        """Durably enqueue an execution run for a worker."""


async def create_execution_run(
    *, organisation_id: UUID, task_id: UUID, plan_id: UUID, session: AsyncSession,
    dispatcher: TaskDispatcher,
) -> ExecutionRun:
    plan = await session.scalar(
        select(Plan).where(Plan.id == plan_id, Plan.task_id == task_id, Plan.organisation_id == organisation_id)
    )
    if plan is None:
        raise ExecutionPolicyError("Plan is not available in the requested organisation")

    steps = list(
        await session.scalars(select(PlanStep).where(
            PlanStep.plan_id == plan.id,
            PlanStep.organisation_id == organisation_id,
        ).order_by(PlanStep.sequence))
    )
    for step in steps:
        if not step.tool_key:
            continue
        tool = await session.scalar(select(Tool).where(Tool.key == step.tool_key, Tool.is_active.is_(True)))
        if tool is None:
            raise ExecutionPolicyError(f"Tool '{step.tool_key}' is not registered")
        permission = await session.scalar(
            select(ToolPermission).where(
                ToolPermission.organisation_id == organisation_id,
                ToolPermission.tool_id == tool.id,
                ToolPermission.action_key == step.tool_key,
                ToolPermission.allowed.is_(True),
            )
        )
        if permission is None:
            raise ExecutionPolicyError(f"Tool '{step.tool_key}' is not permitted for this organisation")
        if tool.requires_approval or step.requires_approval:
            approval = await session.scalar(
                select(Approval).where(
                    Approval.organisation_id == organisation_id,
                    Approval.task_id == task_id,
                    Approval.plan_step_id == step.id,
                    Approval.action_key == step.tool_key,
                    Approval.status == "approved",
                )
            )
            if approval is None:
                raise ExecutionPolicyError(f"Tool step '{step.step_key}' has no approved authorization")

    run = ExecutionRun(
        organisation_id=organisation_id,
        task_id=task_id,
        plan_id=plan_id,
        status="queued",
        attempt=0,
    )
    session.add(run)
    await session.flush()
    session.add(
        ExecutionEvent(
            organisation_id=organisation_id,
            run_id=run.id,
            event_type="execution.queued",
            payload={"plan_id": str(plan_id)},
        )
    )
    await session.commit()
    try:
        await dispatcher.enqueue(run.id, organisation_id)
    except Exception as error:
        run.status = "failed"
        run.completed_at = datetime.now(timezone.utc)
        run.error_message = "Execution dispatch failed"
        session.add(
            ExecutionEvent(
                organisation_id=organisation_id,
                run_id=run.id,
                event_type="execution.dispatch_failed",
                payload={"error": type(error).__name__},
            )
        )
        await session.commit()
        raise
    await session.refresh(run)
    return run
