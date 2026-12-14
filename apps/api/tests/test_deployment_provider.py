import pytest
from uuid import uuid4

from app.deployment_provider import DeploymentRequest, UnconfiguredDeploymentProvider


@pytest.mark.asyncio
async def test_unconfigured_deployment_provider_fails_closed() -> None:
    provider = UnconfiguredDeploymentProvider()
    with pytest.raises(ValueError, match="not configured"):
        await provider.deploy(DeploymentRequest(
            organisation_id=uuid4(),
            project_id=uuid4(),
            build_id=uuid4(),
            environment="preview",
        ))


@pytest.mark.asyncio
async def test_unconfigured_rollback_fails_closed() -> None:
    provider = UnconfiguredDeploymentProvider()
    with pytest.raises(ValueError, match="not configured"):
        await provider.rollback(uuid4())


@pytest.mark.asyncio
async def test_unconfigured_status_fails_closed() -> None:
    provider = UnconfiguredDeploymentProvider()
    with pytest.raises(ValueError, match="not configured"):
        await provider.status(uuid4())
