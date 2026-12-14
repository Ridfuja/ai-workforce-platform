from collections.abc import Mapping
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ModelCompletionRequest
from app.ai.gateway import ModelGateway
from app.models import AuditEvent, Plan, PlanStep, Task


class PlanStepDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_key: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,119}$")
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    agent_key: str = Field(min_length=1, max_length=120)
    tool_key: str | None = Field(default=None, max_length=120)
    input_payload: dict[str, object] = Field(default_factory=dict)
    output_schema: dict[str, object] = Field(default_factory=dict)
    requires_approval: bool = False


class PlanDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    explanation: str = ""
    steps: list[PlanStepDraft] = Field(min_length=1, max_length=50)


class PlanGenerationError(ValueError):
    """Raised when a model response cannot become a safe persisted plan."""


class PlanGenerationService:
    """Turn one structured model response into one durable plan revision."""

    def __init__(self, gateway: ModelGateway) -> None:
        self._gateway = gateway

    @staticmethod
    def validate_draft(output: Mapping[str, object]) -> PlanDraft:
        try:
            return PlanDraft.model_validate(output)
        except ValidationError as error:
            raise PlanGenerationError("Model output is not a valid plan draft") from error

    async def generate(
        self,
        request: ModelCompletionRequest,
        session: AsyncSession,
        created_by_user_id: UUID,
    ) -> Plan:
        if request.task_id is None:
            raise PlanGenerationError("A task is required to generate a plan")

        response = await self._gateway.complete(request)
        draft = self.validate_draft(response.structured_output)
        task = await session.scalar(
            select(Task).where(
                Task.id == request.task_id,
                Task.organisation_id == request.organisation_id,
            )
        )
        if task is None:
            raise PlanGenerationError("Task is not available in the requested organisation")

        latest_revision = await session.scalar(
            select(func.coalesce(func.max(Plan.revision), 0)).where(
                Plan.task_id == task.id,
                Plan.organisation_id == request.organisation_id,
            )
        )
        plan = Plan(
            organisation_id=request.organisation_id,
            task_id=task.id,
            created_by_user_id=created_by_user_id,
            revision=int(latest_revision or 0) + 1,
            explanation=draft.explanation,
            request_snapshot={
                "provider_key": request.provider_key,
                "model_key": request.model_key,
                "messages": [message.model_dump() for message in request.messages],
            },
        )
        session.add(plan)
        try:
            await session.flush()
            for sequence, step in enumerate(draft.steps):
                session.add(
                    PlanStep(
                        organisation_id=request.organisation_id,
                        plan_id=plan.id,
                        sequence=sequence,
                        **step.model_dump(),
                    )
                )
            session.add(
                AuditEvent(
                    organisation_id=request.organisation_id,
                    actor_user_id=created_by_user_id,
                    event_type="plan.generated",
                    resource_type="plan",
                    resource_id=str(plan.id),
                )
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        await session.refresh(plan)
        return plan
