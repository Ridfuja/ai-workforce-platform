import io
import zipfile

import pytest

from app.skills import SkillValidationError, validate_skill_markdown, validate_skill_zip


SKILL = """---
name: Website Research
key: website-research
description: Research a website brief
version: 1
inputs: brief
outputs: findings
---
Collect and summarize relevant findings.
"""


def test_skill_markdown_requires_metadata_and_returns_digest() -> None:
    package = validate_skill_markdown(SKILL)
    assert package.manifest["key"] == "website-research"
    assert len(package.digest) == 64


def test_skill_zip_rejects_traversal() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../escape.txt", "unsafe")
        archive.writestr("SKILL.md", SKILL)
    with pytest.raises(SkillValidationError, match="traversal"):
        validate_skill_zip(buffer.getvalue())


def test_skill_zip_requires_root_skill_file() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("nested/SKILL.md", SKILL)
    with pytest.raises(SkillValidationError, match="root"):
        validate_skill_zip(buffer.getvalue())
