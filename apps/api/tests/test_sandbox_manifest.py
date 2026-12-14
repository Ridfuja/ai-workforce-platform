from uuid import uuid4

import pytest

from app.sandbox import SandboxPolicyError, create_sandbox_request


def test_sandbox_manifest_is_bounded_and_preserved() -> None:
    manifest = ({"path": "src/app.tsx", "storage_key": "org/build/src/app.tsx", "size_bytes": 12},)
    request = create_sandbox_request(
        organisation_id=uuid4(), project_id=uuid4(), build_id=uuid4(),
        command=("npm", "run", "test"), artifact_manifest=manifest,
    )
    assert request.artifact_manifest == manifest


def test_sandbox_manifest_rejects_traversal() -> None:
    with pytest.raises(SandboxPolicyError):
        create_sandbox_request(
            organisation_id=uuid4(), project_id=uuid4(), build_id=uuid4(),
            command=("npm", "run", "test"),
            artifact_manifest=({"path": "../secret", "storage_key": "safe", "size_bytes": 1},),
        )
