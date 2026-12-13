from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.build_queue import BuildDispatcher
from app.dependencies import current_user, require_csrf, require_permission
from app.models import AuditEvent, Membership, Project, ProjectBrief, ProjectBuild, ProjectFile, User
from app.core.config import get_settings


class BuildRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organisation_id: UUID
    project_id: UUID
    brief_id: UUID
    revision: int
    status: str
    provider_key: str | None
    model_key: str | None
    error_message: str | None


class ProjectFileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    path: str
    content_type: str
    size_bytes: int
    sha256: str


class BuildEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_type: str
    resource_type: str
    resource_id: str
    created_at: datetime


class BuildWithFiles(BuildRead):
    files: list[ProjectFileRead]
    events: list[BuildEventRead]


router = APIRouter(prefix="/api/v1/projects", tags=["project-builds"])


async def _build_events(session: AsyncSession, build_id: UUID) -> list[AuditEvent]:
    return list(await session.scalars(
        select(AuditEvent)
        .where(AuditEvent.resource_type == "project_build", AuditEvent.resource_id == str(build_id))
        .order_by(AuditEvent.created_at)
    ))


@router.post("/{project_id}/builds", response_model=BuildRead, status_code=status.HTTP_202_ACCEPTED)
async def queue_build(
    project_id: UUID,
    organisation_id: UUID,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("projects.update")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> ProjectBuild:
    del membership
    project = await session.scalar(select(Project).where(Project.id == project_id, Project.organisation_id == organisation_id))
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    brief = await session.scalar(
        select(ProjectBrief).where(ProjectBrief.project_id == project_id, ProjectBrief.organisation_id == organisation_id)
        .order_by(ProjectBrief.revision.desc())
    )
    if not brief:
        raise HTTPException(status_code=409, detail="Submit a project brief before requesting a build")
    latest_revision = await session.scalar(select(func.max(ProjectBuild.revision)).where(ProjectBuild.project_id == project_id))
    build = ProjectBuild(
        organisation_id=organisation_id,
        project_id=project_id,
        brief_id=brief.id,
        created_by_user_id=user.id,
        revision=(latest_revision or 0) + 1,
        status="queued",
    )
    session.add(build)
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=user.id,
        event_type="project.build.queued",
        resource_type="project_build",
        resource_id=str(build.id),
    ))
    await session.commit()
    await session.refresh(build)
    return build


@router.post("/{project_id}/builds/{build_id}/regenerate", response_model=BuildRead, status_code=status.HTTP_202_ACCEPTED)
async def regenerate_build(
    project_id: UUID,
    build_id: UUID,
    organisation_id: UUID,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("projects.update")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> ProjectBuild:
    del membership
    existing = await session.scalar(
        select(ProjectBuild).where(
            ProjectBuild.id == build_id,
            ProjectBuild.project_id == project_id,
            ProjectBuild.organisation_id == organisation_id,
        ).with_for_update()
    )
    if not existing:
        raise HTTPException(status_code=404, detail="Build not found")
    if existing.status not in {"ready", "failed", "cancelled"}:
        raise HTTPException(status_code=409, detail="Only a completed build can be regenerated")
    latest_revision = await session.scalar(select(func.max(ProjectBuild.revision)).where(ProjectBuild.project_id == project_id))
    build = ProjectBuild(
        organisation_id=organisation_id,
        project_id=project_id,
        brief_id=existing.brief_id,
        created_by_user_id=user.id,
        revision=(latest_revision or 0) + 1,
        status="queued",
    )
    session.add(build)
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=user.id,
        event_type="project.build.regenerated",
        resource_type="project_build",
        resource_id=str(build.id),
    ))
    await session.commit()
    await session.refresh(build)
    return build


@router.get("/{project_id}/builds", response_model=list[BuildWithFiles])
async def list_builds(
    project_id: UUID,
    organisation_id: UUID,
    membership: Membership = Depends(require_permission("projects.read")),
    session: AsyncSession = Depends(get_session),
) -> list[BuildWithFiles]:
    del membership
    project = await session.scalar(select(Project.id).where(Project.id == project_id, Project.organisation_id == organisation_id))
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    builds = list(await session.scalars(
        select(ProjectBuild).where(ProjectBuild.project_id == project_id, ProjectBuild.organisation_id == organisation_id)
        .order_by(ProjectBuild.revision.desc())
    ))
    response: list[BuildWithFiles] = []
    for build in builds:
        files = list(await session.scalars(select(ProjectFile).where(ProjectFile.build_id == build.id).order_by(ProjectFile.path)))
        events = await _build_events(session, build.id)
        response.append(BuildWithFiles.model_validate({**build.__dict__, "files": files, "events": events}))
    return response


@router.post("/{project_id}/builds/{build_id}/scaffold", response_model=BuildRead, status_code=status.HTTP_202_ACCEPTED)
async def generate_starter_scaffold(
    project_id: UUID,
    build_id: UUID,
    organisation_id: UUID,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("projects.update")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> ProjectBuild:
    del membership
    build = await session.scalar(
        select(ProjectBuild).where(
            ProjectBuild.id == build_id,
            ProjectBuild.project_id == project_id,
            ProjectBuild.organisation_id == organisation_id,
        ).with_for_update()
    )
    if not build:
        raise HTTPException(status_code=404, detail="Build not found")
    if build.status != "queued":
        raise HTTPException(status_code=409, detail="Build is not queued")
    brief = await session.get(ProjectBrief, build.brief_id)
    if not brief:
        raise HTTPException(status_code=409, detail="Build brief is unavailable")
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=user.id,
        event_type="project.build.generation_requested",
        resource_type="project_build",
        resource_id=str(build.id),
    ))
    await session.commit()
    dispatcher = BuildDispatcher(get_settings().redis_url)
    try:
        await dispatcher.enqueue(build.id)
    except Exception:
        build.status = "failed"
        build.error_message = "Build dispatch failed"
        session.add(AuditEvent(
            organisation_id=organisation_id,
            actor_user_id=user.id,
            event_type="project.build.dispatch_failed",
            resource_type="project_build",
            resource_id=str(build.id),
        ))
        await session.commit()
        raise HTTPException(status_code=503, detail="Build dispatch failed")
    finally:
        await dispatcher.close()
    await session.refresh(build)
    return build


@router.get("/{project_id}/builds/{build_id}/events", response_model=list[BuildEventRead])
async def list_build_events(
    project_id: UUID,
    build_id: UUID,
    organisation_id: UUID,
    membership: Membership = Depends(require_permission("projects.read")),
    session: AsyncSession = Depends(get_session),
) -> list[AuditEvent]:
    del membership
    build = await session.scalar(select(ProjectBuild.id).where(
        ProjectBuild.id == build_id,
        ProjectBuild.project_id == project_id,
        ProjectBuild.organisation_id == organisation_id,
    ))
    if not build:
        raise HTTPException(status_code=404, detail="Build not found")
    return await _build_events(session, build_id)


@router.get("/{project_id}/builds/{build_id}/files/{file_id}/download")
async def download_project_file(
    project_id: UUID,
    build_id: UUID,
    file_id: UUID,
    organisation_id: UUID,
    preview: bool = False,
    membership: Membership = Depends(require_permission("projects.read")),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    del membership
    project_file = await session.scalar(
        select(ProjectFile)
        .join(ProjectBuild, ProjectBuild.id == ProjectFile.build_id)
        .where(
            ProjectFile.id == file_id,
            ProjectFile.build_id == build_id,
            ProjectBuild.project_id == project_id,
            ProjectFile.organisation_id == organisation_id,
            ProjectBuild.organisation_id == organisation_id,
        )
    )
    if not project_file:
        raise HTTPException(status_code=404, detail="Project file not found")
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=session.info.get("user_id"),
        event_type="project.file.downloaded",
        resource_type="project_file",
        resource_id=str(project_file.id),
    ))
    await session.commit()
    filename = project_file.path.rsplit("/", 1)[-1].replace('"', "").replace("\r", "").replace("\n", "")
    disposition = "inline" if preview else "attachment"
    return StreamingResponse(
        SkillPackageStorage().stream(project_file.storage_key),
        media_type=project_file.content_type,
        headers={"Content-Disposition": f'{disposition}; filename="{filename}"'},
    )
