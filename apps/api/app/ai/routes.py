from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ModelCompletionRequest, ModelMessage
from app.ai.gateway import ModelGateway, ModelProviderError
from app.ai.planning import PlanGenerationError, PlanGenerationService
from app.db import get_session
from app.dependencies import current_user, require_csrf, require_permission
from app.models import Membership, Plan, PlanStep, User


PLAN_RESPONSE_SCHEMA: dict[str, object] = {
    "type": "object",
    "required": ["steps"],
    "properties": {"steps": {"type": "array"}, "explanation": {"type": "string"}},
}


class PlanGenerateRequest(BaseModel):
    provider_key: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")
    model_key: str = Field(min_length=1, max_length=160)
    messages: tuple[ModelMessage, ...] = Field(min_length=1, max_length=100)
    max_output_tokens: int = Field(default=2048, ge=1, le=32_768)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)


class PlanStepRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sequence: int
    step_key: str
    title: str
    description: str
    agent_key: str
    tool_key: str | None
    input_payload: dict[str, object]
    output_schema: dict[str, object]
    requires_approval: bool
    status: str


class PlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organisation_id: UUID
    task_id: UUID
    revision: int
    status: str
    explanation: str
    steps: list[PlanStepRead]


def get_model_gateway(request: Request) -> ModelGateway:
    gateway = getattr(request.app.state, "model_gateway", None)
    return gateway if isinstance(gateway, ModelGateway) else ModelGateway({})


router = APIRouter(prefix="/api/v1", tags=["plans"])


async def _read_plan(plan: Plan, organisation_id: UUID, session: AsyncSession) -> PlanRead:
    steps = list(
        await session.scalars(
            select(PlanStep).where(
                PlanStep.plan_id == plan.id,
                PlanStep.organisation_id == organisation_id,
            ).order_by(PlanStep.sequence)
        )
    )
    return PlanRead.model_validate({**plan.__dict__, "steps": steps})


@router.post(
    "/tasks/{task_id}/plans",
    response_model=PlanRead,
    status_code=status.HTTP_201_CREATED,
)
async def generate_plan(
    task_id: UUID,
    organisation_id: UUID,
    payload: PlanGenerateRequest,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("tasks.update")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
    gateway: ModelGateway = Depends(get_model_gateway),
) -> PlanRead:
    del membership
    request = ModelCompletionRequest(
        provider_key=payload.provider_key,
        model_key=payload.model_key,
        messages=payload.messages,
        response_schema=PLAN_RESPONSE_SCHEMA,
        organisation_id=organisation_id,
        task_id=task_id,
        max_output_tokens=payload.max_output_tokens,
        temperature=payload.temperature,
    )
    try:
        plan = await PlanGenerationService(gateway).generate(request, session, user.id)
    except PlanGenerationError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except ModelProviderError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return await _read_plan(plan, organisation_id, session)


@router.get("/tasks/{task_id}/plans", response_model=list[PlanRead])
async def list_plans(
    task_id: UUID,
    organisation_id: UUID,
    membership: Membership = Depends(require_permission("tasks.read")),
    session: AsyncSession = Depends(get_session),
) -> list[PlanRead]:
    del membership
    plans = list(
        await session.scalars(
            select(Plan)
            .where(Plan.task_id == task_id, Plan.organisation_id == organisation_id)
            .order_by(Plan.revision.desc())
        )
    )
    return [await _read_plan(plan, organisation_id, session) for plan in plans]
