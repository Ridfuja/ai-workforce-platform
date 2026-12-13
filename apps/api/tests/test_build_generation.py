import pytest

from app.build_generation import BuildGenerationError, safe_project_path


def test_generated_paths_reject_traversal() -> None:
    with pytest.raises(BuildGenerationError):
        safe_project_path("../outside.txt")


def test_generated_paths_normalize_separators() -> None:
    assert safe_project_path("src\\app\\page.tsx") == "src/app/page.tsx"
