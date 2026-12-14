from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.dependencies import current_user, require_csrf, require_permission
from app.models import AuditEvent, Membership, Project, ProjectBrief, User


class BriefCreate(BaseModel):
    goal: str = Field(min_length=10, max_length=20_000)
    app_type: str = Field(min_length=2, max_length=80)
    target_users: str = Field(default="", max_length=10_000)
    requested_features: list[str] = Field(default_factory=list, max_length=50)
    design_preferences: str = Field(default="", max_length=10_000)
    constraints: str = Field(default="", max_length=10_000)


class BriefRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organisation_id: UUID
    project_id: UUID
    workspace_id: UUID
    created_by_user_id: UUID
    revision: int
    status: str
    goal: str
    app_type: str
    target_users: str
    requested_features: list[object]
    design_preferences: str
    constraints: str


router = APIRouter(prefix="/api/v1/projects", tags=["project-briefs"])


@router.post("/{project_id}/briefs", response_model=BriefRead, status_code=status.HTTP_201_CREATED)
async def create_brief(
    project_id: UUID,
    organisation_id: UUID,
    payload: BriefCreate,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("projects.update")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> ProjectBrief:
    del membership
    project = await session.scalar(
        select(Project).where(Project.id == project_id, Project.organisation_id == organisation_id)
    )
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    latest_revision = await session.scalar(
        select(func.max(ProjectBrief.revision)).where(
            ProjectBrief.project_id == project_id,
            ProjectBrief.organisation_id == organisation_id,
        )
    )
    brief = ProjectBrief(
        organisation_id=organisation_id,
        project_id=project.id,
        workspace_id=project.workspace_id,
        created_by_user_id=user.id,
        revision=(latest_revision or 0) + 1,
        status="submitted",
        **payload.model_dump(),
    )
    session.add(brief)
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=user.id,
        event_type="project.brief.submitted",
        resource_type="project_brief",
        resource_id=str(brief.id),
    ))
    await session.commit()
    await session.refresh(brief)
    return brief


@router.get("/{project_id}/briefs", response_model=list[BriefRead])
async def list_briefs(
    project_id: UUID,
    organisation_id: UUID,
    membership: Membership = Depends(require_permission("projects.read")),
    session: AsyncSession = Depends(get_session),
) -> list[ProjectBrief]:
    del membership
    project = await session.scalar(
        select(Project.id).where(Project.id == project_id, Project.organisation_id == organisation_id)
    )
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return list(await session.scalars(
        select(ProjectBrief)
        .where(ProjectBrief.project_id == project_id, ProjectBrief.organisation_id == organisation_id)
        .order_by(ProjectBrief.revision.desc())
    ))
