"""Policy-enforced boundary for invoking registered tool adapters.

This module deliberately does not execute shell commands or install packages.
Those capabilities must be supplied by a separately isolated adapter.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID


class ToolExecutionDenied(PermissionError):
    """Raised when a tool request fails a policy check."""


class ToolExecutionFailed(RuntimeError):
    """Raised when an approved adapter cannot produce a bounded result."""


@dataclass(frozen=True)
class RegisteredTool:
    key: str
    input_schema: Mapping[str, object]
    timeout_seconds: int = 60
    requires_approval: bool = True
    is_active: bool = True


@dataclass(frozen=True)
class ToolRequest:
    organisation_id: UUID
    actor_user_id: UUID
    tool_key: str
    action_key: str
    input: Mapping[str, object]
    allowed: bool
    approved: bool
    idempotency_key: str


@dataclass(frozen=True)
class ToolResult:
    status: str
    output: Mapping[str, object]


class ToolAdapter(Protocol):
    async def execute(self, payload: Mapping[str, object]) -> Mapping[str, object]:
        """Execute one already-authorized request."""


AuditCallback = Callable[[str, ToolRequest, Mapping[str, object]], Awaitable[None]]


class ToolRuntime:
    """Small, explicit policy boundary shared by API and workers."""

    def __init__(
        self,
        adapters: Mapping[str, ToolAdapter],
        audit: AuditCallback | None = None,
        max_output_bytes: int = 1_000_000,
    ) -> None:
        self._adapters = dict(adapters)
        self._audit = audit
        self._max_output_bytes = max_output_bytes

    async def execute(self, tool: RegisteredTool, request: ToolRequest) -> ToolResult:
        try:
            self._validate_request(tool, request)
        except ToolExecutionDenied as error:
            await self._record("tool.execution.denied", request, {"error": str(error)})
            raise
        adapter = self._adapters.get(tool.key)
        if adapter is None:
            await self._record("tool.execution.denied", request, {"error": "adapter_missing"})
            raise ToolExecutionDenied("Tool adapter is not registered")
        await self._record("tool.execution.started", request, {"tool_key": tool.key})
        try:
            output = await asyncio.wait_for(
                adapter.execute(request.input),
                timeout=max(1, min(tool.timeout_seconds, 300)),
            )
            self._validate_output(output)
        except asyncio.TimeoutError as error:
            await self._record("tool.execution.timed_out", request, {"tool_key": tool.key})
            raise ToolExecutionFailed("Tool execution timed out") from error
        except ToolExecutionFailed:
            raise
        except Exception as error:
            await self._record(
                "tool.execution.failed",
                request,
                {"tool_key": tool.key, "error": type(error).__name__},
            )
            raise ToolExecutionFailed("Tool execution failed") from error
        await self._record("tool.execution.completed", request, {"tool_key": tool.key})
        return ToolResult(status="completed", output=output)

    def _validate_request(self, tool: RegisteredTool, request: ToolRequest) -> None:
        if not tool.is_active:
            raise ToolExecutionDenied("Tool is inactive")
        if request.tool_key != tool.key or request.action_key != tool.key:
            raise ToolExecutionDenied("Tool action does not match the registered tool")
        if not request.allowed:
            raise ToolExecutionDenied("Tool is not permitted for this organisation")
        if tool.requires_approval and not request.approved:
            raise ToolExecutionDenied("Tool approval is required")
        if not request.idempotency_key or len(request.idempotency_key) > 160:
            raise ToolExecutionDenied("A valid idempotency key is required")
        schema = tool.input_schema
        if schema.get("type", "object") != "object" or not isinstance(request.input, Mapping):
            raise ToolExecutionDenied("Tool input must be an object")
        properties = schema.get("properties", {})
        if not isinstance(properties, Mapping):
            raise ToolExecutionDenied("Tool input schema is invalid")
        required = schema.get("required", [])
        if not isinstance(required, list) or any(name not in request.input for name in required):
            raise ToolExecutionDenied("Required tool input is missing")
        if any(name not in properties for name in request.input):
            raise ToolExecutionDenied("Unknown tool input is not allowed")
        for name, value in request.input.items():
            definition = properties.get(name)
            if not isinstance(definition, Mapping):
                raise ToolExecutionDenied("Tool input schema is invalid")
            expected = definition.get("type")
            if expected == "string" and not isinstance(value, str):
                raise ToolExecutionDenied("Tool input type is invalid")
            if expected == "integer" and (not isinstance(value, int) or isinstance(value, bool)):
                raise ToolExecutionDenied("Tool input type is invalid")
            if expected == "boolean" and not isinstance(value, bool):
                raise ToolExecutionDenied("Tool input type is invalid")
            if expected == "object" and not isinstance(value, Mapping):
                raise ToolExecutionDenied("Tool input type is invalid")
            if expected == "array" and not isinstance(value, list):
                raise ToolExecutionDenied("Tool input type is invalid")

    def _validate_output(self, output: Mapping[str, object]) -> None:
        if not isinstance(output, Mapping):
            raise ToolExecutionFailed("Tool output must be an object")
        try:
            encoded = json.dumps(output, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError) as error:
            raise ToolExecutionFailed("Tool output is not serializable") from error
        if len(encoded) > self._max_output_bytes:
            raise ToolExecutionFailed("Tool output exceeds the configured limit")

    async def _record(self, event_type: str, request: ToolRequest, metadata: Mapping[str, object]) -> None:
        if self._audit is not None:
            await self._audit(event_type, request, metadata)
