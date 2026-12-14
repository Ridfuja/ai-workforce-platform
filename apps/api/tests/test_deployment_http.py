from uuid import uuid4

import httpx
import pytest

from app.deployment_provider import DeploymentRequest, HttpDeploymentProvider


@pytest.mark.asyncio
async def test_http_deployment_provider_validates_provider_url(monkeypatch) -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"url": "https://preview.example.com/project"})

    transport = httpx.MockTransport(handler)
    original = httpx.AsyncClient

    def client_factory(*args, **kwargs):
        kwargs["transport"] = transport
        return original(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client_factory)
    result = await HttpDeploymentProvider("https://deploy.example", "secret", "provider").deploy(
        DeploymentRequest(uuid4(), uuid4(), uuid4(), "preview")
    )
    assert result.provider_key == "provider"
    assert result.url.startswith("https://")


@pytest.mark.asyncio
async def test_http_deployment_provider_reads_status(monkeypatch) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path.startswith("/v1/deployments/")
        return httpx.Response(200, json={"status": "active", "url": "https://preview.example.com/project"})

    transport = httpx.MockTransport(handler)
    original = httpx.AsyncClient

    def client_factory(*args, **kwargs):
        kwargs["transport"] = transport
        return original(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client_factory)
    result = await HttpDeploymentProvider("https://deploy.example", "secret", "provider").status(uuid4())

    assert result.state == "active"
    assert result.url == "https://preview.example.com/project"


@pytest.mark.asyncio
async def test_http_deployment_provider_rejects_http_result_when_required(monkeypatch) -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"url": "http://insecure.example.com/project"})

    transport = httpx.MockTransport(handler)
    original = httpx.AsyncClient

    def client_factory(*args, **kwargs):
        kwargs["transport"] = transport
        return original(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client_factory)
    with pytest.raises(ValueError, match="invalid URL"):
        await HttpDeploymentProvider("https://deploy.example", "secret", "provider", require_https=True).deploy(
            DeploymentRequest(uuid4(), uuid4(), uuid4(), "production")
        )
