from app.skills import validate_skill_markdown


def test_skill_lifecycle_package_is_validatable_before_activation() -> None:
    package = validate_skill_markdown(
        "---\nname: Sales Research\nkey: sales-research\ndescription: Research leads\n"
        "version: 1\ninputs: lead\noutputs: findings\n---\nUse approved sources only.\n"
    )
    assert package.manifest["version"] == 1
    assert package.instructions.endswith("approved sources only.")
