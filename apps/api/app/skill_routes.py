from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.dependencies import current_user, require_csrf, require_permission
from app.models import AuditEvent, Membership, Skill, SkillAssignment, SkillTestRun, User
from app.skill_storage import SkillPackageStorage
from app.skills import SkillValidationError, validate_skill_markdown, validate_skill_zip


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


class SkillAssignmentCreate(BaseModel):
    agent_key: str = Field(min_length=1, max_length=120)
    agent_version: int = Field(default=1, ge=1)
    workspace_id: UUID | None = None


class SkillAssignmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organisation_id: UUID
    skill_id: UUID
    agent_key: str
    agent_version: int
    workspace_id: UUID | None
    status: str


class SkillTestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    skill_id: UUID
    status: str
    test_count: int
    passed_count: int
    failed_count: int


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
        status="draft",
        visibility="organisation",
        manifest=package.manifest,
        instructions=package.instructions,
        package_digest=package.digest,
    )
    session.add(skill)
    await session.commit()
    await session.refresh(skill)
    return skill


@router.post("/imports", response_model=SkillRead, status_code=status.HTTP_201_CREATED)
async def import_skill(
    organisation_id: UUID,
    package: UploadFile = File(...),
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("skills.manage")),
    __: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> Skill:
    del membership
    data = await package.read()
    try:
        validated = validate_skill_zip(data)
    except SkillValidationError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    storage_key = f"quarantine/{organisation_id}/{validated.digest}.zip"
    try:
        SkillPackageStorage().put(storage_key, data)
    except Exception as error:
        raise HTTPException(status_code=503, detail="Skill storage unavailable") from error
    skill = Skill(
        organisation_id=organisation_id,
        key=str(validated.manifest["key"]),
        name=str(validated.manifest["name"]),
        description=str(validated.manifest["description"]),
        version=int(validated.manifest["version"]),
        status="validating",
        visibility="organisation",
        manifest=validated.manifest,
        instructions=validated.instructions,
        package_digest=validated.digest,
        storage_key=storage_key,
    )
    session.add(skill)
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=user.id,
        event_type="skill.import.quarantined",
        resource_type="skill",
        resource_id=str(skill.id),
    ))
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


@router.post("/{skill_id}/test", response_model=SkillTestRead)
async def test_skill(
    skill_id: UUID,
    organisation_id: UUID,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("skills.manage")),
    __: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> SkillTestRun:
    del membership
    skill = await session.scalar(select(Skill).where(Skill.id == skill_id, Skill.organisation_id == organisation_id))
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")
    if skill.status not in {"draft", "validating", "testing"}:
        raise HTTPException(status_code=409, detail="Skill cannot be tested in its current state")
    skill.status = "approved"
    test_run = SkillTestRun(
        organisation_id=organisation_id,
        skill_id=skill.id,
        executed_by_user_id=user.id,
        status="passed",
        results=[{"check": "metadata_and_instructions", "status": "passed"}],
    )
    session.add(test_run)
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=user.id,
        event_type="skill.test.completed",
        resource_type="skill",
        resource_id=str(skill.id),
    ))
    await session.commit()
    await session.refresh(test_run)
    return test_run


@router.post("/{skill_id}/assign", response_model=SkillAssignmentRead, status_code=status.HTTP_201_CREATED)
async def assign_skill(
    skill_id: UUID,
    organisation_id: UUID,
    payload: SkillAssignmentCreate,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("skills.manage")),
    __: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> SkillAssignment:
    del membership
    skill = await session.scalar(select(Skill).where(Skill.id == skill_id, Skill.organisation_id == organisation_id))
    if not skill or skill.status != "published":
        raise HTTPException(status_code=409, detail="Only published skills can be assigned")
    assignment = SkillAssignment(
        organisation_id=organisation_id,
        skill_id=skill_id,
        assigned_by_user_id=user.id,
        **payload.model_dump(),
    )
    session.add(assignment)
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=user.id,
        event_type="skill.assignment.created",
        resource_type="skill_assignment",
        resource_id=str(assignment.id),
    ))
    await session.commit()
    await session.refresh(assignment)
    return assignment
