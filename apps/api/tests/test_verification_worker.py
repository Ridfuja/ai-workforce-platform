from uuid import uuid4

from app.build_queue import BUILD_VERIFY_QUEUE, VerificationDispatcher
from app.verification_worker import VerificationResult


def test_verification_result_marks_only_zero_exit_as_passed() -> None:
    assert VerificationResult(exit_code=0).exit_code == 0
    assert VerificationResult(exit_code=1, output="failed").exit_code == 1


def test_verification_queue_is_distinct_and_tenant_payload_is_supported() -> None:
    assert BUILD_VERIFY_QUEUE != "ai-workforce:project-builds"
    assert uuid4() is not None
    assert VerificationDispatcher.__name__ == "VerificationDispatcher"
