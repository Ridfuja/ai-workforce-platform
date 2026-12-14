import json

import httpx
import pytest

from app.ai.contracts import ModelCompletionRequest, ModelMessage
from app.ai.gateway import ModelProviderError
from app.ai.openai_provider import OpenAIProvider


def _request() -> ModelCompletionRequest:
    return ModelCompletionRequest(
        provider_key="openai",
        model_key="test-model",
        messages=(ModelMessage(role="user", content="Return a file list"),),
        response_schema={
            "type": "object",
            "required": ["files"],
            "properties": {"files": {"type": "array"}},
        },
        organisation_id="00000000-0000-0000-0000-000000000001",
        max_output_tokens=100,
        temperature=0,
    )


@pytest.mark.asyncio
async def test_openai_provider_posts_structured_responses_request(monkeypatch) -> None:
    captured: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["payload"] = request.read().decode()
        return httpx.Response(
            200,
            json={
                "id": "resp_test",
                "status": "completed",
                "output_text": '{"files": []}',
                "usage": {"input_tokens": 4, "output_tokens": 2},
            },
        )

    transport = httpx.MockTransport(handler)
    original = httpx.AsyncClient

    def client_factory(*args, **kwargs):
        kwargs["transport"] = transport
        return original(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client_factory)
    response = await OpenAIProvider("secret", "https://api.example.test/v1").complete(_request())

    assert captured["path"] == "/v1/responses"
    assert json.loads(str(captured["payload"]))["store"] is False
    assert response.structured_output == {"files": []}
    assert response.provider_request_id == "resp_test"
    assert response.usage.input_tokens == 4


@pytest.mark.asyncio
async def test_openai_provider_retries_transient_failures(monkeypatch) -> None:
    calls = 0

    async def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={"status": "completed", "output_text": '{"files": []}'})

    transport = httpx.MockTransport(handler)
    original = httpx.AsyncClient

    def client_factory(*args, **kwargs):
        kwargs["transport"] = transport
        return original(*args, **kwargs)

    async def no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(httpx, "AsyncClient", client_factory)
    monkeypatch.setattr("app.ai.openai_provider.asyncio.sleep", no_sleep)
    await OpenAIProvider("secret", "https://api.example.test/v1", max_retries=1).complete(_request())

    assert calls == 2


@pytest.mark.asyncio
async def test_openai_provider_does_not_retry_authentication_failures(monkeypatch) -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "invalid"}})

    transport = httpx.MockTransport(handler)
    original = httpx.AsyncClient

    def client_factory(*args, **kwargs):
        kwargs["transport"] = transport
        return original(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client_factory)
    with pytest.raises(ModelProviderError, match="rejected") as error:
        await OpenAIProvider("secret", "https://api.example.test/v1", max_retries=2).complete(_request())

    assert error.value.retryable is False
