import pytest
from types import SimpleNamespace
from uuid import uuid4

from app.ai.contracts import ModelCompletionResponse, ModelUsage
from app.build_generation import BuildGenerationError, ProjectGenerationService, safe_project_path


def test_generated_paths_reject_traversal() -> None:
    with pytest.raises(BuildGenerationError):
        safe_project_path("../outside.txt")


def test_generated_paths_normalize_separators() -> None:
    assert safe_project_path("src\\app\\page.tsx") == "src/app/page.tsx"


class FakeGateway:
    async def complete(self, request):
        assert request.provider_key == "openai"
        return ModelCompletionResponse(
            provider_key="openai",
            model_key="test-model",
            structured_output={
                "files": [{
                    "path": "src/app/page.tsx",
                    "content": "export default function Home() { return <main /> }",
                    "content_type": "text/typescript",
                }],
            },
            finish_reason="completed",
            usage=ModelUsage(),
        )


@pytest.mark.asyncio
async def test_project_generation_validates_structured_files() -> None:
    brief = SimpleNamespace(
        goal="Build a landing page",
        app_type="marketing site",
        target_users="customers",
        requested_features=["contact form"],
        design_preferences="minimal",
        constraints="none",
    )
    files = await ProjectGenerationService(FakeGateway(), "openai", "test-model").generate(brief, uuid4())
    assert files[0].path == "src/app/page.tsx"
    assert files[0].content_type == "text/typescript"


@pytest.mark.asyncio
async def test_project_generation_rejects_duplicate_paths() -> None:
    class DuplicateGateway(FakeGateway):
        async def complete(self, request):
            response = await super().complete(request)
            return response.model_copy(update={
                "structured_output": {
                    "files": [
                        {"path": "README.md", "content": "a", "content_type": "text/plain"},
                        {"path": "README.md", "content": "b", "content_type": "text/plain"},
                    ]
                }
            })

    with pytest.raises(BuildGenerationError, match="duplicate"):
        await ProjectGenerationService(DuplicateGateway(), "openai", "test-model").generate(
            SimpleNamespace(
                goal="Build a site", app_type="site", target_users="users",
                requested_features=[], design_preferences="", constraints="",
            ),
            uuid4(),
        )
