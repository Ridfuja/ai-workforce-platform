from uuid import uuid4

import pytest

from app.ai.contracts import ModelCompletionRequest, ModelCompletionResponse, ModelMessage, ModelUsage
from app.ai.gateway import ModelGateway, ModelProviderError


def request() -> ModelCompletionRequest:
    return ModelCompletionRequest(
        provider_key="test",
        model_key="structured-test-v1",
        messages=(ModelMessage(role="user", content="Create a plan"),),
        response_schema={"type": "object", "required": ["steps"]},
        organisation_id=uuid4(),
    )


class FakeProvider:
    key = "test"

    async def complete(self, completion: ModelCompletionRequest) -> ModelCompletionResponse:
        return ModelCompletionResponse(
            provider_key=self.key,
            model_key=completion.model_key,
            structured_output={"steps": []},
            finish_reason="completed",
            usage=ModelUsage(input_tokens=3, output_tokens=2),
            provider_request_id="fake-request-1",
        )


class InvalidOutputProvider(FakeProvider):
    async def complete(self, completion: ModelCompletionRequest) -> ModelCompletionResponse:
        response = await super().complete(completion)
        return response.model_copy(update={"structured_output": {}})


@pytest.mark.asyncio
async def test_gateway_routes_to_registered_provider() -> None:
    result = await ModelGateway({"test": FakeProvider()}).complete(request())

    assert result.structured_output == {"steps": []}
    assert result.provider_request_id == "fake-request-1"


@pytest.mark.asyncio
async def test_gateway_rejects_unregistered_provider() -> None:
    with pytest.raises(ModelProviderError, match="No model provider"):
        await ModelGateway({}).complete(request())


@pytest.mark.asyncio
async def test_gateway_rejects_structured_output_missing_required_field() -> None:
    with pytest.raises(ModelProviderError, match="missing required fields"):
        await ModelGateway({"test": InvalidOutputProvider()}).complete(request())


def test_request_validates_provider_key_and_bounds() -> None:
    with pytest.raises(ValueError):
        ModelCompletionRequest(
            provider_key="Invalid Provider",
            model_key="test",
            messages=(ModelMessage(role="user", content="hello"),),
            response_schema={"type": "object"},
            organisation_id=uuid4(),
        )
