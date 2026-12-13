import pytest
from pydantic import ValidationError

from app.brief_routes import BriefCreate


def test_brief_requires_a_meaningful_goal() -> None:
    with pytest.raises(ValidationError):
        BriefCreate(goal="too short", app_type="web app")


def test_brief_accepts_typed_product_inputs() -> None:
    brief = BriefCreate(
        goal="Create a simple client portal for project updates",
        app_type="web application",
        requested_features=["authentication", "project timeline"],
    )
    assert brief.requested_features == ["authentication", "project timeline"]
