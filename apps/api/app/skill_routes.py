from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.dependencies import current_user, require_csrf, require_permission
from app.models import Membership, Skill, User
from app.skills import SkillValidationError, validate_skill_markdown


class SkillCreate(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{1,159}$")
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=10_000)
    version: int = Field(default=1, ge=1)
    instructions: str = Field(min_length=1, max_length=1_000_000)


class SkillRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organisation_id: UUID | None
    key: str
    name: str
    description: str
    version: int
    status: str
    visibility: str
    manifest: dict[str, object]
    package_digest: str


router = APIRouter(prefix="/api/v1/skills", tags=["skills"])


@router.post("", response_model=SkillRead, status_code=status.HTTP_201_CREATED)
async def create_skill(
    organisation_id: UUID,
    payload: SkillCreate,
    _: User = Depends(current_user),
    membership: Membership = Depends(require_permission("skills.manage")),
    __: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> Skill:
    del membership
    try:
        package = validate_skill_markdown(payload.instructions)
    except SkillValidationError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    skill = Skill(
        organisation_id=organisation_id,
        key=payload.key,
        name=payload.name,
        description=payload.description,
        version=payload.version,
        status="approved",
        visibility="organisation",
        manifest=package.manifest,
        instructions=package.instructions,
        package_digest=package.digest,
    )
    session.add(skill)
    await session.commit()
    await session.refresh(skill)
    return skill


@router.get("", response_model=list[SkillRead])
async def list_skills(
    organisation_id: UUID,
    membership: Membership = Depends(require_permission("workspaces.read")),
    session: AsyncSession = Depends(get_session),
) -> list[Skill]:
    del membership
    result = await session.scalars(
        select(Skill).where(
            (Skill.organisation_id == organisation_id) | (Skill.organisation_id.is_(None)),
            Skill.status.in_(["approved", "published", "active"]),
        )
    )
    return list(result)


@router.post("/{skill_id}/publish", response_model=SkillRead)
async def publish_skill(
    skill_id: UUID,
    organisation_id: UUID,
    membership: Membership = Depends(require_permission("skills.manage")),
    __: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> Skill:
    del membership
    skill = await session.scalar(
        select(Skill).where(Skill.id == skill_id, Skill.organisation_id == organisation_id)
    )
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")
    if skill.status != "approved":
        raise HTTPException(status_code=409, detail="Only approved skills can be published")
    skill.status = "published"
    await session.commit()
    await session.refresh(skill)
    return skill
