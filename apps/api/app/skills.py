"""Validation for untrusted skill packages before registry persistence."""
from __future__ import annotations

import hashlib
import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any


class SkillValidationError(ValueError):
    pass


@dataclass(frozen=True)
class SkillPackage:
    manifest: dict[str, Any]
    instructions: str
    digest: str


def _parse_front_matter(content: str) -> dict[str, Any]:
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        raise SkillValidationError("SKILL.md must begin with YAML front matter")
    try:
        end = lines.index("---", 1)
    except ValueError as error:
        raise SkillValidationError("SKILL.md front matter is not closed") from error
    values: dict[str, Any] = {}
    for line in lines[1:end]:
        if ":" not in line:
            raise SkillValidationError("SKILL.md contains invalid front matter")
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not key or not value:
            raise SkillValidationError("SKILL.md front matter has an empty field")
        values[key] = value
    required = {"name", "key", "description", "version", "inputs", "outputs"}
    if required - values.keys():
        raise SkillValidationError("SKILL.md is missing required metadata")
    try:
        values["version"] = int(values["version"])
    except ValueError as error:
        raise SkillValidationError("SKILL.md version must be an integer") from error
    if values["version"] < 1:
        raise SkillValidationError("SKILL.md version must be positive")
    return values


def validate_skill_markdown(content: str) -> SkillPackage:
    if len(content.encode("utf-8")) > 1_000_000:
        raise SkillValidationError("SKILL.md exceeds the 1 MB limit")
    manifest = _parse_front_matter(content)
    body = content.split("---", 2)[-1].strip()
    if not body:
        raise SkillValidationError("SKILL.md must contain instructions")
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return SkillPackage(manifest=manifest, instructions=body, digest=digest)


def validate_skill_zip(data: bytes, *, max_files: int = 100, max_bytes: int = 10_000_000) -> SkillPackage:
    if len(data) > max_bytes:
        raise SkillValidationError("Skill package exceeds the size limit")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise SkillValidationError("Skill package is not a valid ZIP archive") from error
    infos = archive.infolist()
    if len(infos) > max_files:
        raise SkillValidationError("Skill package contains too many files")
    for info in infos:
        path = PurePosixPath(info.filename)
        if path.is_absolute() or ".." in path.parts:
            raise SkillValidationError("Skill package contains a traversal path")
        if info.is_dir():
            continue
        if (info.external_attr >> 16) & 0o170000 == 0o120000:
            raise SkillValidationError("Skill package must not contain symlinks")
    try:
        content = archive.read("SKILL.md").decode("utf-8")
    except KeyError as error:
        raise SkillValidationError("Skill package must contain SKILL.md at its root") from error
    except UnicodeDecodeError as error:
        raise SkillValidationError("SKILL.md must be UTF-8") from error
    package = validate_skill_markdown(content)
    manifest = {**package.manifest, "files": [info.filename for info in infos if not info.is_dir()]}
    return SkillPackage(manifest=manifest, instructions=package.instructions, digest=hashlib.sha256(data).hexdigest())
