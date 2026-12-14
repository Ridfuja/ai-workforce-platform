import pytest

from app.ai.worker import ExecutionWorker


def test_worker_has_bounded_retry_default() -> None:
    worker = ExecutionWorker(None, None)
    assert worker._max_attempts == 3


@pytest.mark.parametrize("attempts", [0, -1])
def test_worker_normalizes_invalid_retry_limit(attempts: int) -> None:
    worker = ExecutionWorker(None, None, max_attempts=attempts)
    assert worker._max_attempts == 1
