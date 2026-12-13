from collections.abc import Mapping
from typing import Protocol

from app.ai.contracts import ModelCompletionRequest, ModelCompletionResponse


class ModelProviderError(RuntimeError):
    """Safe, provider-neutral error raised by a model adapter."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class ModelProvider(Protocol):
    key: str

    async def complete(self, request: ModelCompletionRequest) -> ModelCompletionResponse:
        """Return a validated structured response for the supplied request."""


def _validate_structured_output(
    output: dict[str, object], schema: Mapping[str, object]
) -> None:
    """Validate the response shape without coupling the gateway to a provider SDK.

    The platform currently needs object-shaped plans and tool arguments. This
    deliberately supports the JSON Schema primitives required for those
    contracts and rejects unsupported schemas rather than silently accepting an
    unvalidated provider response.
    """

    if schema.get("type") != "object":
        raise ModelProviderError(
            "Structured response schemas must have type 'object'",
            retryable=False,
        )

    properties = schema.get("properties", {})
    required = schema.get("required", [])
    if not isinstance(properties, Mapping) or not isinstance(required, list):
        raise ModelProviderError("Structured response schema is invalid", retryable=False)

    missing = [name for name in required if isinstance(name, str) and name not in output]
    if missing:
        raise ModelProviderError(
            f"Structured response is missing required fields: {', '.join(missing)}",
            retryable=False,
        )

    for name, field_schema in properties.items():
        if name not in output:
            continue
        if not isinstance(name, str) or not isinstance(field_schema, Mapping):
            raise ModelProviderError("Structured response schema is invalid", retryable=False)
        expected_type = field_schema.get("type")
        if expected_type is None:
            continue
        value = output[name]
        valid = {
            "object": isinstance(value, dict),
            "array": isinstance(value, list),
            "string": isinstance(value, str),
            "number": isinstance(value, (int, float)) and not isinstance(value, bool),
            "integer": isinstance(value, int) and not isinstance(value, bool),
            "boolean": isinstance(value, bool),
            "null": value is None,
        }.get(expected_type)
        if valid is not True:
            raise ModelProviderError(
                f"Structured response field '{name}' does not match its declared type",
                retryable=False,
            )


class ModelGateway:
    """Route requests to explicitly registered provider adapters."""

    def __init__(self, providers: Mapping[str, ModelProvider]) -> None:
        self._providers = dict(providers)
        if any(key != provider.key for key, provider in self._providers.items()):
            raise ValueError("Provider registry keys must match provider.key")

    async def complete(self, request: ModelCompletionRequest) -> ModelCompletionResponse:
        provider = self._providers.get(request.provider_key)
        if provider is None:
            raise ModelProviderError(
                f"No model provider is registered for '{request.provider_key}'",
                retryable=False,
            )
        try:
            response = await provider.complete(request)
        except ModelProviderError:
            raise
        except TimeoutError as error:
            raise ModelProviderError("Model provider timed out", retryable=True) from error
        except Exception as error:
            raise ModelProviderError("Model provider request failed", retryable=True) from error
        if response.provider_key != request.provider_key or response.model_key != request.model_key:
            raise ModelProviderError("Model provider returned mismatched response metadata")
        _validate_structured_output(response.structured_output, request.response_schema)
        return response
