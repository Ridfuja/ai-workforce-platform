"""Provider-neutral AI contracts and gateway primitives."""

from app.ai.contracts import ModelCompletionRequest, ModelCompletionResponse, ModelUsage
from app.ai.approvals import ApprovalError, decide_approval, request_approval
from app.ai.gateway import ModelGateway, ModelProvider, ModelProviderError
from app.ai.planning import PlanDraft, PlanGenerationError, PlanGenerationService, PlanStepDraft
from app.ai.providers import ModelProviderRegistry, ModelRoute
from app.ai.dispatcher import RedisTaskDispatcher
from app.ai.worker import ExecutionWorker

__all__ = [
    "ModelCompletionRequest",
    "ModelCompletionResponse",
    "ModelGateway",
    "ModelProvider",
    "ModelProviderError",
    "ModelUsage",
    "ApprovalError",
    "decide_approval",
    "request_approval",
    "PlanDraft",
    "PlanGenerationError",
    "PlanGenerationService",
    "PlanStepDraft",
    "ModelProviderRegistry",
    "ModelRoute",
    "RedisTaskDispatcher",
    "ExecutionWorker",
]
