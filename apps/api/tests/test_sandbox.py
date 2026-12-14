from uuid import uuid4

import pytest

from app.sandbox import SandboxLimits, SandboxPolicyError, create_sandbox_request, docker_run_command


def test_sandbox_request_is_network_disabled_and_bounded() -> None:
    request = create_sandbox_request(
        organisation_id=uuid4(),
        project_id=uuid4(),
        build_id=uuid4(),
        command=("npm", "run", "build"),
    )
    assert request.network_enabled is False
    assert request.workdir == "/workspace"
    assert request.limits.timeout_seconds == 300


@pytest.mark.parametrize(
    "command",
    [
        ("sh", "-c", "npm run build"),
        ("npm", "run", "build", "&&", "curl", "example.com"),
        ("npm", "run", "test", ">", "/tmp/output"),
    ],
)
def test_sandbox_rejects_non_allowlisted_or_composed_commands(command: tuple[str, ...]) -> None:
    with pytest.raises(SandboxPolicyError):
        create_sandbox_request(
            organisation_id=uuid4(), project_id=uuid4(), build_id=uuid4(), command=command
        )


def test_sandbox_rejects_excessive_limits() -> None:
    with pytest.raises(SandboxPolicyError):
        create_sandbox_request(
            organisation_id=uuid4(),
            project_id=uuid4(),
            build_id=uuid4(),
            command=("npm", "run", "build"),
            limits=SandboxLimits(memory_megabytes=8192),
        )


def test_docker_command_is_hardened_and_requires_pinned_image() -> None:
    request = create_sandbox_request(
        organisation_id=uuid4(), project_id=uuid4(), build_id=uuid4(), command=("npm", "run", "test")
    )
    command = docker_run_command(
        request,
        image="registry.example.invalid/workforce-sandbox@sha256:" + "a" * 64,
        source_directory="C:/sandbox/source",
        artifact_directory="C:/sandbox/artifacts",
    )
    assert "--network=none" in command
    assert "--read-only" in command
    assert "--cap-drop=ALL" in command
    assert "--user=10001:10001" in command
    assert command[-4:] == (
        "registry.example.invalid/workforce-sandbox@sha256:" + "a" * 64,
        "npm",
        "run",
        "test",
    )
    with pytest.raises(SandboxPolicyError):
        docker_run_command(request, image="workforce-sandbox:latest", source_directory="src", artifact_directory="artifacts")
