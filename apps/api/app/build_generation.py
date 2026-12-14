from __future__ import annotations

import hashlib
import html
import json
from dataclasses import dataclass
from pathlib import PurePosixPath
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.ai.contracts import ModelCompletionRequest, ModelMessage
from app.ai.gateway import ModelGateway
from app.models import ProjectBrief


class BuildGenerationError(ValueError):
    pass


@dataclass(frozen=True)
class GeneratedFile:
    path: str
    content: bytes
    content_type: str

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.content).hexdigest()


class GeneratedFileDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=512)
    content: str = Field(max_length=2_000_000)
    content_type: str = Field(min_length=1, max_length=160)


class ProjectFileDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    files: list[GeneratedFileDraft] = Field(min_length=1, max_length=100)


PROJECT_FILE_RESPONSE_SCHEMA: dict[str, object] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["files"],
    "properties": {
        "files": {
            "type": "array",
            "minItems": 1,
            "maxItems": 100,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["path", "content", "content_type"],
                "properties": {
                    "path": {"type": "string", "minLength": 1, "maxLength": 512},
                    "content": {"type": "string", "maxLength": 2_000_000},
                    "content_type": {"type": "string", "minLength": 1, "maxLength": 160},
                },
            },
        },
    },
}


def safe_project_path(path: str) -> str:
    normalized = path.replace("\\", "/")
    candidate = PurePosixPath(normalized)
    if candidate.is_absolute() or ".." in candidate.parts or not normalized or normalized.startswith("/"):
        raise BuildGenerationError("Generated file path is unsafe")
    return str(candidate)


def starter_files(brief: ProjectBrief) -> list[GeneratedFile]:
    package = {
        "private": True,
        "scripts": {"dev": "next dev", "build": "next build", "start": "next start"},
        "dependencies": {"next": "16.5.1", "react": "19.0.0", "react-dom": "19.0.0"},
    }
    readme = (
        f"# Project starter\n\n{brief.goal}\n\n"
        f"App type: {brief.app_type}\n\n"
        "This scaffold was generated from the approved project brief.\n"
    ).encode("utf-8")
    page = (
        "export default function HomePage() {\n"
        f"  return <main><h1>{html.escape(brief.app_type.title())} starter</h1><p>{html.escape(brief.goal)}</p></main>;\n"
        "}\n"
    ).encode("utf-8")
    return [
        GeneratedFile("README.md", readme, "text/markdown"),
        GeneratedFile("package.json", json.dumps(package, indent=2).encode("utf-8"), "application/json"),
        GeneratedFile("src/app/page.tsx", page, "text/typescript"),
    ]


class ProjectGenerationService:
    """Generate a bounded project file set from a structured model response."""

    def __init__(self, gateway: ModelGateway, provider_key: str, model_key: str) -> None:
        self._gateway = gateway
        self._provider_key = provider_key
        self._model_key = model_key

    async def generate(self, brief: ProjectBrief, organisation_id: UUID) -> list[GeneratedFile]:
        brief_payload = json.dumps(
            {
                "goal": brief.goal,
                "app_type": brief.app_type,
                "target_users": brief.target_users,
                "requested_features": brief.requested_features,
                "design_preferences": brief.design_preferences,
                "constraints": brief.constraints,
            },
            ensure_ascii=False,
        )
        request = ModelCompletionRequest(
            provider_key=self._provider_key,
            model_key=self._model_key,
            messages=(
                ModelMessage(
                    role="system",
                    content=(
                        "Generate a small, runnable project starter from the brief. "
                        "Return only the requested structured file set. Keep paths relative, "
                        "do not include secrets, binaries, generated dependencies, or shell commands."
                    ),
                ),
                ModelMessage(role="user", content=f"Project brief:\n{brief_payload}"),
            ),
            response_schema=PROJECT_FILE_RESPONSE_SCHEMA,
            organisation_id=organisation_id,
            max_output_tokens=32_768,
            temperature=0.2,
        )
        response = await self._gateway.complete(request)
        if response.finish_reason != "completed":
            raise BuildGenerationError("Model did not complete project generation")
        try:
            draft = ProjectFileDraft.model_validate(response.structured_output)
        except ValidationError as error:
            raise BuildGenerationError("Model output is not a valid project file set") from error
        generated: list[GeneratedFile] = []
        seen_paths: set[str] = set()
        for file in draft.files:
            path = safe_project_path(file.path)
            if path in seen_paths:
                raise BuildGenerationError("Model returned duplicate project paths")
            seen_paths.add(path)
            generated.append(GeneratedFile(path, file.content.encode("utf-8"), file.content_type))
        return generated
