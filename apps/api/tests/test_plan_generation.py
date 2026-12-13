import pytest

from app.ai.planning import PlanGenerationError, PlanGenerationService


def test_plan_draft_requires_at_least_one_step() -> None:
    with pytest.raises(PlanGenerationError):
        PlanGenerationService.validate_draft({"explanation": "No work"})


def test_plan_draft_rejects_unknown_fields() -> None:
    with pytest.raises(PlanGenerationError):
        PlanGenerationService.validate_draft(
            {
                "steps": [
                    {
                        "step_key": "research",
                        "title": "Research",
                        "agent_key": "researcher",
                        "unexpected": "not executable",
                    }
                ]
            }
        )


def test_plan_draft_accepts_approval_metadata() -> None:
    draft = PlanGenerationService.validate_draft(
        {
            "explanation": "A controlled plan",
            "steps": [
                {
                    "step_key": "publish",
                    "title": "Publish result",
                    "agent_key": "publisher",
                    "tool_key": "content.publish",
                    "requires_approval": True,
                }
            ],
        }
    )

    assert draft.steps[0].requires_approval is True
