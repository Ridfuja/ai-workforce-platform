from app.build_queue import DEPLOYMENT_ROLLBACK_QUEUE


def test_rollback_has_a_dedicated_durable_queue() -> None:
    assert DEPLOYMENT_ROLLBACK_QUEUE == "ai-workforce:deployment-rollbacks"
