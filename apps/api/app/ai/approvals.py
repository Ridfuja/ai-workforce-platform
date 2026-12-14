from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Approval, ApprovalEvent, Plan, PlanStep


class ApprovalError(ValueError):
    """Raised when an approval transition violates policy or lifecycle rules."""


async def request_approval(
    *,
    organisation_id: UUID,
    task_id: UUID,
    plan_step_id: UUID,
    requested_by_user_id: UUID,
    required_role_key: str,
    action_key: str,
    payload_digest: str,
    reason: str,
    session: AsyncSession,
) -> Approval:
    step = await session.scalar(
        select(PlanStep)
        .join(Plan, Plan.id == PlanStep.plan_id)
        .where(
            PlanStep.id == plan_step_id,
            Plan.task_id == task_id,
            Plan.organisation_id == organisation_id,
            PlanStep.organisation_id == organisation_id,
        )
    )
    if step is None:
        raise ApprovalError("Plan step is not available in the requested organisation")
    if not step.requires_approval:
        raise ApprovalError("This plan step does not require approval")

    approval = Approval(
        organisation_id=organisation_id,
        task_id=task_id,
        plan_step_id=plan_step_id,
        requested_by_user_id=requested_by_user_id,
        required_role_key=required_role_key,
        action_key=action_key,
        payload_digest=payload_digest,
        reason=reason,
    )
    session.add(approval)
    await session.flush()
    session.add(
        ApprovalEvent(
            organisation_id=organisation_id,
            approval_id=approval.id,
            actor_user_id=requested_by_user_id,
            event_type="approval.requested",
            to_status="requested",
            reason=reason,
        )
    )
    await session.commit()
    await session.refresh(approval)
    return approval


async def decide_approval(
    *, approval_id: UUID, organisation_id: UUID, actor_user_id: UUID, approved: bool,
    reason: str, session: AsyncSession,
) -> Approval:
    approval = await session.scalar(
        select(Approval)
        .where(Approval.id == approval_id, Approval.organisation_id == organisation_id)
        .with_for_update()
    )
    if approval is None:
        raise ApprovalError("Approval not found")
    if approval.status != "requested":
        raise ApprovalError("Approval has already reached a terminal state")
    if approval.requested_by_user_id == actor_user_id:
        raise ApprovalError("The requester cannot approve the same action")

    now = datetime.now(timezone.utc)
    approval.status = "approved" if approved else "rejected"
    approval.decided_by_user_id = actor_user_id
    approval.decided_at = now
    approval.rejection_reason = None if approved else (reason or "Rejected by approver")
    session.add(
        ApprovalEvent(
            organisation_id=organisation_id,
            approval_id=approval.id,
            actor_user_id=actor_user_id,
            event_type="approval.decided",
            from_status="requested",
            to_status=approval.status,
            reason=reason,
        )
    )
    await session.commit()
    await session.refresh(approval)
    return approval
