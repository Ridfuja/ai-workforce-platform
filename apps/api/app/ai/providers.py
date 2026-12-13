from collections.abc import Mapping
from dataclasses import dataclass

from app.ai.gateway import ModelGateway, ModelProvider, ModelProviderError


@dataclass(frozen=True)
class ModelRoute:
    route_key: str
    provider_key: str
    model_key: str


class ModelProviderRegistry:
    """Explicit provider and route registry for application startup wiring."""

    def __init__(
        self,
        providers: Mapping[str, ModelProvider] | None = None,
        routes: Mapping[str, ModelRoute] | None = None,
    ) -> None:
        self._providers = dict(providers or {})
        self._routes = dict(routes or {})
        for key, provider in self._providers.items():
            if key != provider.key:
                raise ValueError("Provider registry keys must match provider.key")
        for key, route in self._routes.items():
            if key != route.route_key or route.provider_key not in self._providers:
                raise ValueError("Model routes must reference registered providers")

    def gateway(self) -> ModelGateway:
        return ModelGateway(self._providers)

    def resolve(self, route_key: str) -> ModelRoute:
        route = self._routes.get(route_key)
        if route is None:
            raise ModelProviderError(f"No model route is registered for '{route_key}'")
        return route
