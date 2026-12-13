import pytest

from app.ai.contracts import ModelCompletionRequest, ModelCompletionResponse, ModelUsage
from app.ai.gateway import ModelProviderError
from app.ai.providers import ModelProviderRegistry, ModelRoute


class FakeProvider:
    key = "test"

    async def complete(self, request: ModelCompletionRequest) -> ModelCompletionResponse:
        return ModelCompletionResponse(
            provider_key=self.key,
            model_key=request.model_key,
            structured_output={"steps": []},
            finish_reason="completed",
            usage=ModelUsage(),
        )


def test_registry_resolves_only_registered_routes() -> None:
    provider = FakeProvider()
    registry = ModelProviderRegistry(
        {provider.key: provider},
        {"planning": ModelRoute("planning", provider.key, "structured-test-v1")},
    )

    assert registry.resolve("planning").model_key == "structured-test-v1"
    assert registry.gateway() is not None


def test_registry_rejects_unknown_route() -> None:
    with pytest.raises(ModelProviderError):
        ModelProviderRegistry().resolve("missing")
