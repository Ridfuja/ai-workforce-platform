from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ModelMessage(BaseModel):
    """Provider-neutral message content supplied to a model adapter."""

    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=200_000)


class ModelCompletionRequest(BaseModel):
    """Validated input for one structured model completion."""

    model_config = ConfigDict(frozen=True)

    provider_key: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")
    model_key: str = Field(min_length=1, max_length=160)
    messages: tuple[ModelMessage, ...] = Field(min_length=1, max_length=100)
    response_schema: dict[str, object] = Field(min_length=1)
    organisation_id: UUID
    task_id: UUID | None = None
    max_output_tokens: int = Field(default=2048, ge=1, le=32_768)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)


class ModelUsage(BaseModel):
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    estimated_cost_micros: int = Field(default=0, ge=0)


class ModelCompletionResponse(BaseModel):
    """Provider-neutral structured result returned by a model adapter."""

    model_config = ConfigDict(frozen=True)

    provider_key: str
    model_key: str
    structured_output: dict[str, object]
    finish_reason: Literal["completed", "length", "refused", "error"]
    usage: ModelUsage
    provider_request_id: str | None = None
