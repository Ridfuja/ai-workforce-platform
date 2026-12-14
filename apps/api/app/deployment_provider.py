"""Provider-neutral deployment adapter contract."""

from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import UUID

import httpx

from app.sandbox import SandboxPolicyError


@dataclass(frozen=True)
class DeploymentRequest:
    organisation_id: UUID
    project_id: UUID
    build_id: UUID
    environment: str


@dataclass(frozen=True)
class DeploymentResult:
    provider_key: str
    url: str


@dataclass(frozen=True)
class DeploymentStatus:
    state: Literal["queued", "deploying", "active", "failed", "rolled_back"]
    url: str | None = None


class DeploymentProvider(Protocol):
    key: str

    async def deploy(self, request: DeploymentRequest) -> DeploymentResult:
        """Create or update the requested deployment and return its URL."""

    async def rollback(self, deployment_id: UUID) -> None:
        """Rollback a provider deployment."""

    async def status(self, deployment_id: UUID) -> DeploymentStatus:
        """Return the provider's current deployment state."""


class UnconfiguredDeploymentProvider:
    key = "unconfigured"

    async def deploy(self, request: DeploymentRequest) -> DeploymentResult:
        del request
        raise SandboxPolicyError("A deployment provider is not configured")

    async def rollback(self, deployment_id: UUID) -> None:
        del deployment_id
        raise SandboxPolicyError("A deployment provider is not configured")

    async def status(self, deployment_id: UUID) -> DeploymentStatus:
        del deployment_id
        raise SandboxPolicyError("A deployment provider is not configured")


class HttpDeploymentProvider:
    """Generic provider contract for an external deployment control plane."""

    def __init__(
        self,
        endpoint: str,
        token: str,
        key: str,
        timeout_seconds: float = 30.0,
        require_https: bool = False,
    ) -> None:
        self._endpoint = endpoint.rstrip("/")
        self._token = token
        self.key = key
        self._timeout_seconds = timeout_seconds
        self._require_https = require_https

    async def deploy(self, request: DeploymentRequest) -> DeploymentResult:
        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            response = await client.post(
                f"{self._endpoint}/v1/deployments",
                headers={"Authorization": f"Bearer {self._token}"},
                json={
                    "organisation_id": str(request.organisation_id),
                    "project_id": str(request.project_id),
                    "build_id": str(request.build_id),
                    "environment": request.environment,
                },
            )
        if response.is_error:
            raise SandboxPolicyError("Deployment provider rejected the request")
        try:
            data = response.json()
            url = data["url"]
        except (ValueError, KeyError, TypeError) as error:
            raise SandboxPolicyError("Deployment provider returned an invalid response") from error
        allowed_schemes = ("https://",) if self._require_https else ("http://", "https://")
        if not isinstance(url, str) or not url.startswith(allowed_schemes):
            raise SandboxPolicyError("Deployment provider returned an invalid URL")
        return DeploymentResult(provider_key=self.key, url=url)

    async def rollback(self, deployment_id: UUID) -> None:
        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            response = await client.post(
                f"{self._endpoint}/v1/deployments/{deployment_id}/rollback",
                headers={"Authorization": f"Bearer {self._token}"},
            )
        if response.is_error:
            raise SandboxPolicyError("Deployment provider rejected the rollback")

    async def status(self, deployment_id: UUID) -> DeploymentStatus:
        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            response = await client.get(
                f"{self._endpoint}/v1/deployments/{deployment_id}",
                headers={"Authorization": f"Bearer {self._token}"},
            )
        if response.is_error:
            raise SandboxPolicyError("Deployment provider rejected the status request")
        try:
            data = response.json()
            state = data["status"]
            url = data.get("url")
        except (ValueError, KeyError, TypeError) as error:
            raise SandboxPolicyError("Deployment provider returned an invalid status") from error
        if state not in {"queued", "deploying", "active", "failed", "rolled_back"}:
            raise SandboxPolicyError("Deployment provider returned an unknown status")
        allowed_schemes = ("https://",) if self._require_https else ("http://", "https://")
        if url is not None and (not isinstance(url, str) or not url.startswith(allowed_schemes)):
            raise SandboxPolicyError("Deployment provider returned an invalid status URL")
        return DeploymentStatus(state=state, url=url)
