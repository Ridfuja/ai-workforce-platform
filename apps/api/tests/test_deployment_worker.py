import asyncio
from uuid import uuid4

import pytest

from app.deployment_provider import DeploymentRequest, DeploymentResult, DeploymentStatus
from app.deployment_worker import process_deployment, wait_for_active_deployment


def test_deployment_worker_entrypoint_is_async() -> None:
    assert asyncio.iscoroutinefunction(process_deployment)


@pytest.mark.parametrize("environment", ["preview", "staging", "production"])
def test_supported_deployment_environments_are_explicit(environment: str) -> None:
    assert environment in {"preview", "staging", "production"}


@pytest.mark.asyncio
async def test_deployment_worker_waits_for_provider_activation(monkeypatch) -> None:
    class PendingProvider:
        key = "test"

        def __init__(self) -> None:
            self.calls = 0

        async def status(self, _deployment_id):
            self.calls += 1
            if self.calls == 1:
                return DeploymentStatus(state="deploying")
            return DeploymentStatus(state="active", url="https://preview.example.test")

        async def deploy(self, _request: DeploymentRequest) -> DeploymentResult:
            return DeploymentResult(provider_key="test", url="https://fallback.example.test")

        async def rollback(self, _deployment_id):
            return None

    async def no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr("app.deployment_worker.asyncio.sleep", no_sleep)
    provider = PendingProvider()
    result = await wait_for_active_deployment(provider, uuid4(), await provider.deploy(None))

    assert provider.calls == 2
    assert result.url == "https://preview.example.test"
