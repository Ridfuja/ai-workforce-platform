from __future__ import annotations

import hashlib
import html
import json
from dataclasses import dataclass
from pathlib import PurePosixPath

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
        "dependencies": {"next": "15.1.0", "react": "19.0.0", "react-dom": "19.0.0"},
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
