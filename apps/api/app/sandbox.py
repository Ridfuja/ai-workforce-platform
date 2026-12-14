"""Safety policy for project verification sandbox requests.

The policy is intentionally separate from the container launcher. A launcher
must consume this validated request and apply the limits at the runtime layer.
"""

from dataclasses import dataclass
from collections.abc import Awaitable, Callable
from pathlib import PurePosixPath
from uuid import UUID

import httpx


class SandboxPolicyError(ValueError):
    """Raised when a requested sandbox operation is unsafe or unsupported."""


@dataclass(frozen=True)
class SandboxLimits:
    timeout_seconds: int = 300
    memory_megabytes: int = 512
    cpu_count: int = 1
    output_bytes: int = 1_000_000
    artifact_bytes: int = 25_000_000


@dataclass(frozen=True)
class SandboxRequest:
    organisation_id: UUID
    project_id: UUID
    build_id: UUID
    command: tuple[str, ...]
    workdir: str
    network_enabled: bool
    limits: SandboxLimits
    artifact_manifest: tuple[dict[str, object], ...] = ()


@dataclass(frozen=True)
class SandboxResult:
    exit_code: int
    output: str


CommandRunner = Callable[[tuple[str, ...]], Awaitable[int]]


_ALLOWED_COMMANDS = {
    ("npm", "run", "build"),
    ("npm", "run", "test"),
}
_FORBIDDEN_TOKENS = {"&&", "||", ";", "|", ">", ">>", "<", "$", "`"}


def create_sandbox_request(
    *,
    organisation_id: UUID,
    project_id: UUID,
    build_id: UUID,
    command: tuple[str, ...],
    workdir: str = "/workspace",
    limits: SandboxLimits | None = None,
    artifact_manifest: tuple[dict[str, object], ...] = (),
) -> SandboxRequest:
    selected_limits = limits or SandboxLimits()
    if command not in _ALLOWED_COMMANDS:
        raise SandboxPolicyError("Command is not allowlisted")
    if any(not token or token in _FORBIDDEN_TOKENS or "\\" in token for token in command):
        raise SandboxPolicyError("Command contains an unsafe token")
    if workdir != "/workspace":
        raise SandboxPolicyError("Sandbox workdir is fixed")
    if selected_limits.timeout_seconds < 1 or selected_limits.timeout_seconds > 900:
        raise SandboxPolicyError("Sandbox timeout is outside the permitted range")
    if selected_limits.memory_megabytes < 128 or selected_limits.memory_megabytes > 4096:
        raise SandboxPolicyError("Sandbox memory limit is outside the permitted range")
    if selected_limits.cpu_count < 1 or selected_limits.cpu_count > 4:
        raise SandboxPolicyError("Sandbox CPU limit is outside the permitted range")
    if selected_limits.output_bytes < 1 or selected_limits.output_bytes > 10_000_000:
        raise SandboxPolicyError("Sandbox output limit is outside the permitted range")
    if selected_limits.artifact_bytes < 1 or selected_limits.artifact_bytes > 100_000_000:
        raise SandboxPolicyError("Sandbox artifact limit is outside the permitted range")
    total_bytes = 0
    for item in artifact_manifest:
        path = item.get("path")
        storage_key = item.get("storage_key")
        size_bytes = item.get("size_bytes")
        if not isinstance(path, str) or not path or PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts:
            raise SandboxPolicyError("Sandbox artifact path is unsafe")
        if not isinstance(storage_key, str) or not storage_key or ".." in PurePosixPath(storage_key).parts:
            raise SandboxPolicyError("Sandbox storage key is unsafe")
        if not isinstance(size_bytes, int) or isinstance(size_bytes, bool) or size_bytes < 0:
            raise SandboxPolicyError("Sandbox artifact size is invalid")
        total_bytes += size_bytes
        if total_bytes > selected_limits.artifact_bytes:
            raise SandboxPolicyError("Sandbox artifact limit is exceeded")
    return SandboxRequest(
        organisation_id=organisation_id,
        project_id=project_id,
        build_id=build_id,
        command=command,
        workdir=workdir,
        network_enabled=False,
        limits=selected_limits,
        artifact_manifest=artifact_manifest,
    )


def docker_run_command(
    request: SandboxRequest,
    *,
    image: str,
    source_directory: str,
    artifact_directory: str,
) -> tuple[str, ...]:
    """Build a shell-free Docker invocation for a dedicated sandbox runner."""
    if "@sha256:" not in image:
        raise SandboxPolicyError("Sandbox image must be pinned by digest")
    if any(token in value for value in (source_directory, artifact_directory) for token in ("\n", "\r", ",")):
        raise SandboxPolicyError("Sandbox mount path contains an unsafe character")
    memory = f"{request.limits.memory_megabytes}m"
    return (
        "docker",
        "run",
        "--rm",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=10001:10001",
        f"--cpus={request.limits.cpu_count}",
        f"--memory={memory}",
        "--pids-limit=128",
        "--tmpfs=/tmp:rw,noexec,nosuid,size=64m",
        f"--mount=type=bind,src={source_directory},dst=/workspace,readonly",
        f"--mount=type=bind,src={artifact_directory},dst=/artifacts,rw",
        image,
        *request.command,
    )


class DockerSandboxAdapter:
    """Adapter seam for a separately provisioned Docker sandbox service."""

    def __init__(self, image: str, source_directory: str, artifact_directory: str, runner: CommandRunner) -> None:
        self._image = image
        self._source_directory = source_directory
        self._artifact_directory = artifact_directory
        self._runner = runner

    async def run(self, request: SandboxRequest) -> int:
        command = docker_run_command(
            request,
            image=self._image,
            source_directory=self._source_directory,
            artifact_directory=self._artifact_directory,
        )
        return await self._runner(command)


class HttpSandboxExecutor:
    """Client for a separately deployed sandbox execution service."""

    def __init__(self, endpoint: str, token: str, timeout_seconds: float = 30.0) -> None:
        self._endpoint = endpoint.rstrip("/")
        self._token = token
        self._timeout_seconds = timeout_seconds

    async def run(self, request: SandboxRequest) -> SandboxResult:
        payload = {
            "organisation_id": str(request.organisation_id),
            "project_id": str(request.project_id),
            "build_id": str(request.build_id),
            "command": list(request.command),
            "workdir": request.workdir,
            "network_enabled": request.network_enabled,
            "limits": request.limits.__dict__,
            "artifact_manifest": list(request.artifact_manifest),
        }
        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            response = await client.post(
                f"{self._endpoint}/v1/execute",
                headers={"Authorization": f"Bearer {self._token}"},
                json=payload,
            )
        if response.is_error:
            raise SandboxPolicyError("Sandbox executor rejected the request")
        try:
            data = response.json()
            exit_code = data["exit_code"]
            output = data.get("output", "")
        except (ValueError, KeyError, TypeError) as error:
            raise SandboxPolicyError("Sandbox executor returned an invalid response") from error
        if not isinstance(exit_code, int) or isinstance(exit_code, bool) or not isinstance(output, str):
            raise SandboxPolicyError("Sandbox executor returned invalid result fields")
        return SandboxResult(exit_code=exit_code, output=output[: request.limits.output_bytes])
