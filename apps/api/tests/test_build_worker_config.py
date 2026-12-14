import pytest

from app import build_worker
from app.build_generation import BuildGenerationError


def test_build_generation_fails_closed_without_model_provider(monkeypatch) -> None:
    monkeypatch.setattr(build_worker, "configured_gateway", lambda: None)

    with pytest.raises(BuildGenerationError, match="not configured"):
        build_worker.configured_generation_service()
