import asyncio
from uuid import uuid4

import pytest

from app.ai.tool_runtime import (
    RegisteredTool,
    ToolExecutionDenied,
    ToolExecutionFailed,
    ToolRequest,
    ToolRuntime,
)


class EchoAdapter:
    async def execute(self, payload):
        return {"echo": payload["value"]}


class SlowAdapter:
    async def execute(self, payload):
        await asyncio.sleep(1.1)
        return {"ok": True}


def request(**overrides):
    values = {
        "organisation_id": uuid4(),
        "actor_user_id": uuid4(),
        "tool_key": "file.inspect",
        "action_key": "file.inspect",
        "input": {"value": "safe"},
        "allowed": True,
        "approved": True,
        "idempotency_key": "run-1",
    }
    values.update(overrides)
    return ToolRequest(**values)


@pytest.mark.asyncio
async def test_runtime_requires_policy_before_adapter() -> None:
    runtime = ToolRuntime({"file.inspect": EchoAdapter()})
    tool = RegisteredTool("file.inspect", {"type": "object", "properties": {"value": {"type": "string"}}, "required": ["value"]})

    with pytest.raises(ToolExecutionDenied):
        await runtime.execute(tool, request(allowed=False))
    with pytest.raises(ToolExecutionDenied):
        await runtime.execute(tool, request(approved=False))


@pytest.mark.asyncio
async def test_runtime_executes_allowlisted_adapter_and_audits_without_payload() -> None:
    events = []

    async def audit(event_type, tool_request, metadata):
        events.append((event_type, metadata))

    runtime = ToolRuntime({"file.inspect": EchoAdapter()}, audit=audit)
    tool = RegisteredTool("file.inspect", {"type": "object", "properties": {"value": {}}, "required": ["value"]})
    result = await runtime.execute(tool, request())

    assert result.output == {"echo": "safe"}
    assert [event[0] for event in events] == [
        "tool.execution.started",
        "tool.execution.completed",
    ]
    assert all("value" not in metadata for _, metadata in events)


@pytest.mark.asyncio
async def test_runtime_converts_timeout_to_safe_failure() -> None:
    runtime = ToolRuntime({"file.inspect": SlowAdapter()})
    tool = RegisteredTool("file.inspect", {"type": "object", "properties": {"value": {}}, "required": ["value"]}, timeout_seconds=1)

    with pytest.raises(ToolExecutionFailed, match="timed out"):
        await runtime.execute(tool, request())
