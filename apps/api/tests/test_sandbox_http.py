from uuid import uuid4

import httpx
import pytest

from app.sandbox import HttpSandboxExecutor, SandboxLimits, SandboxRequest


@pytest.mark.asyncio
async def test_http_sandbox_executor_sends_bounded_request(monkeypatch) -> None:
    captured: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured["authorization"] = request.headers["authorization"]
        captured["payload"] = request.content
        return httpx.Response(200, json={"exit_code": 0, "output": "ok"})

    transport = httpx.MockTransport(handler)
    original = httpx.AsyncClient

    def client_factory(*args, **kwargs):
        kwargs["transport"] = transport
        return original(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client_factory)
    request = SandboxRequest(
        organisation_id=uuid4(), project_id=uuid4(), build_id=uuid4(),
        command=("npm", "run", "test"), workdir="/workspace",
        network_enabled=False, limits=SandboxLimits(output_bytes=4),
    )
    result = await HttpSandboxExecutor("https://sandbox.example", "secret").run(request)
    assert result.exit_code == 0
    assert result.output == "ok"
    assert captured["authorization"] == "Bearer secret"
