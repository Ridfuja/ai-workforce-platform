import pytest

from app.skills import SkillValidationError, validate_skill_markdown


def test_skill_metadata_is_validated_before_persistence() -> None:
    with pytest.raises(SkillValidationError):
        validate_skill_markdown("---\nname: missing\n---\n")


def test_skill_package_preserves_declared_metadata() -> None:
    package = validate_skill_markdown(
        "---\nname: Research\nkey: research\ndescription: Find facts\n"
        "version: 1\ninputs: brief\noutputs: findings\n---\nUse approved sources.\n"
    )
    assert package.manifest["key"] == "research"
    assert package.instructions == "Use approved sources."
