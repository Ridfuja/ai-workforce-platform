from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.approvals import ApprovalError, decide_approval, request_approval
from app.db import get_session
from app.dependencies import current_user, require_csrf, require_permission
from app.models import Approval, Membership, Role, User


class ApprovalRequestBody(BaseModel):
    task_id: UUID
    plan_step_id: UUID
    required_role_key: str = Field(min_length=1, max_length=80)
    action_key: str = Field(min_length=1, max_length=160)
    payload_digest: str = Field(pattern=r"^[A-Fa-f0-9]{64,128}$")
    reason: str = Field(default="", max_length=10_000)


class ApprovalDecisionBody(BaseModel):
    approved: bool
    reason: str = Field(default="", max_length=10_000)


class ApprovalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organisation_id: UUID
    task_id: UUID
    plan_step_id: UUID
    requested_by_user_id: UUID
    required_role_key: str
    action_key: str
    payload_digest: str
    reason: str
    affected_resources: list[object]
    status: str
    decided_by_user_id: UUID | None
    rejection_reason: str | None


router = APIRouter(prefix="/api/v1", tags=["approvals"])


@router.post("/approvals", response_model=ApprovalRead, status_code=status.HTTP_201_CREATED)
async def create_approval(
    organisation_id: UUID,
    payload: ApprovalRequestBody,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("tasks.update")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> Approval:
    del membership
    try:
        return await request_approval(
            organisation_id=organisation_id,
            task_id=payload.task_id,
            plan_step_id=payload.plan_step_id,
            requested_by_user_id=user.id,
            required_role_key=payload.required_role_key,
            action_key=payload.action_key,
            payload_digest=payload.payload_digest,
            reason=payload.reason,
            session=session,
        )
    except ApprovalError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/approvals/{approval_id}/decision", response_model=ApprovalRead)
async def decide_approval_route(
    approval_id: UUID,
    organisation_id: UUID,
    payload: ApprovalDecisionBody,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("tasks.update")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> Approval:
    role_key = await session.scalar(select(Role.key).where(Role.id == membership.role_id))
    approval = await session.scalar(
        select(Approval).where(
            Approval.id == approval_id,
            Approval.organisation_id == organisation_id,
        )
    )
    if not approval:
        raise HTTPException(status_code=404, detail="Approval not found")
    if role_key != approval.required_role_key:
        raise HTTPException(status_code=403, detail="Required approval role missing")
    try:
        return await decide_approval(
            approval_id=approval_id,
            organisation_id=organisation_id,
            actor_user_id=user.id,
            approved=payload.approved,
            reason=payload.reason,
            session=session,
        )
    except ApprovalError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
