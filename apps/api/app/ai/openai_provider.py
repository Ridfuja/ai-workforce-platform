import asyncio
import json

import httpx

from app.ai.contracts import ModelCompletionRequest, ModelCompletionResponse, ModelUsage
from app.ai.gateway import ModelProviderError


class OpenAIProvider:
    key = "openai"

    def __init__(self, api_key: str, base_url: str, timeout_seconds: float = 60.0, max_retries: int = 2) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries

    async def complete(self, request: ModelCompletionRequest) -> ModelCompletionResponse:
        payload = {
            "model": request.model_key,
            "input": [message.model_dump() for message in request.messages],
            "max_output_tokens": request.max_output_tokens,
            "temperature": request.temperature,
            "store": False,
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "structured_output",
                    "schema": request.response_schema,
                    "strict": True,
                }
            },
        }
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        for attempt in range(self._max_retries + 1):
            try:
                async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout_seconds) as client:
                    response = await client.post("/responses", headers=headers, json=payload)
                if response.status_code >= 500 or response.status_code == 429:
                    raise ModelProviderError("OpenAI provider is temporarily unavailable", retryable=True)
                if response.is_error:
                    raise ModelProviderError("OpenAI provider rejected the request", retryable=False)
                data = response.json()
                output_text = data.get("output_text") or self._output_text(data)
                if not isinstance(output_text, str):
                    raise ModelProviderError("OpenAI provider returned no structured output", retryable=False)
                try:
                    structured_output = json.loads(output_text)
                except json.JSONDecodeError as error:
                    raise ModelProviderError("OpenAI provider returned invalid JSON", retryable=False) from error
                usage = data.get("usage") or {}
                return ModelCompletionResponse(
                    provider_key=self.key,
                    model_key=request.model_key,
                    structured_output=structured_output,
                    finish_reason="completed" if data.get("status") == "completed" else "length",
                    usage=ModelUsage(
                        input_tokens=int(usage.get("input_tokens", 0)),
                        output_tokens=int(usage.get("output_tokens", 0)),
                    ),
                    provider_request_id=data.get("id"),
                )
            except ModelProviderError as error:
                if not error.retryable or attempt >= self._max_retries:
                    raise
                await asyncio.sleep(2**attempt)
            except (httpx.TimeoutException, httpx.NetworkError) as error:
                if attempt >= self._max_retries:
                    raise ModelProviderError("OpenAI provider request failed", retryable=True) from error
                await asyncio.sleep(2**attempt)
            except (ValueError, TypeError) as error:
                raise ModelProviderError("OpenAI provider returned an invalid response", retryable=False) from error

        raise ModelProviderError("OpenAI provider request failed", retryable=True)

    @staticmethod
    def _output_text(data: dict[str, object]) -> str | None:
        output = data.get("output")
        if not isinstance(output, list):
            return None
        for item in output:
            if not isinstance(item, dict) or item.get("type") != "message":
                continue
            content = item.get("content")
            if not isinstance(content, list):
                continue
            for part in content:
                if isinstance(part, dict) and part.get("type") == "output_text" and isinstance(part.get("text"), str):
                    return part["text"]
        return None
