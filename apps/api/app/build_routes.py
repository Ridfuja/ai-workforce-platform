from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.build_queue import BuildDispatcher, DeploymentDispatcher, DeploymentRollbackDispatcher, VerificationDispatcher
from app.dependencies import current_user, require_csrf, require_permission
from app.models import AuditEvent, BuildVerification, Membership, Project, ProjectBrief, ProjectBuild, ProjectDeployment, ProjectFile, ProjectFileVersion, User
from app.core.config import get_settings
from app.build_generation import BuildGenerationError, safe_project_path
from app.skill_storage import SkillPackageStorage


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
    attempt_count: int
    max_attempts: int
    progress_percent: int
    cancel_requested_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None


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


class VerificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organisation_id: UUID
    build_id: UUID
    command: list[object]
    status: str
    exit_code: int | None
    output: str
    error_category: str | None
    started_at: datetime | None
    completed_at: datetime | None


class DeploymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organisation_id: UUID
    project_id: UUID
    build_id: UUID
    environment: str
    status: str
    provider_key: str | None
    url: str | None
    error_category: str | None
    requested_by_user_id: UUID
    approved_by_user_id: UUID | None
    deployed_at: datetime | None
    rolled_back_at: datetime | None


class DeploymentRequest(BaseModel):
    environment: Literal["preview", "staging", "production"] = "preview"


class BuildWithFiles(BuildRead):
    files: list[ProjectFileRead]
    events: list[BuildEventRead]
    verifications: list[VerificationRead]
    deployments: list[DeploymentRead]


class ProjectFileVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    file_id: UUID
    version: int
    content_type: str
    size_bytes: int
    sha256: str
    created_by_user_id: UUID
    created_at: datetime


class ProjectFileUpdate(BaseModel):
    content: str = Field(max_length=1_000_000)


router = APIRouter(prefix="/api/v1/projects", tags=["project-builds"])


async def _build_events(session: AsyncSession, build_id: UUID, organisation_id: UUID) -> list[AuditEvent]:
    return list(await session.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.organisation_id == organisation_id,
            AuditEvent.resource_type == "project_build",
            AuditEvent.resource_id == str(build_id),
        )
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
    latest_revision = await session.scalar(select(func.max(ProjectBuild.revision)).where(
        ProjectBuild.project_id == project_id,
        ProjectBuild.organisation_id == organisation_id,
    ))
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
    dispatcher = BuildDispatcher(get_settings().redis_url)
    try:
        await dispatcher.enqueue(build.id, organisation_id)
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
    latest_revision = await session.scalar(select(func.max(ProjectBuild.revision)).where(
        ProjectBuild.project_id == project_id,
        ProjectBuild.organisation_id == organisation_id,
    ))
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
    dispatcher = BuildDispatcher(get_settings().redis_url)
    try:
        await dispatcher.enqueue(build.id, organisation_id)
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
    return build


@router.post("/{project_id}/builds/{build_id}/cancel", response_model=BuildRead)
async def cancel_build(
    project_id: UUID,
    build_id: UUID,
    organisation_id: UUID,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("projects.update")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> ProjectBuild:
    del membership
    build = await session.scalar(select(ProjectBuild).where(
        ProjectBuild.id == build_id,
        ProjectBuild.project_id == project_id,
        ProjectBuild.organisation_id == organisation_id,
        ProjectBuild.status.in_(["queued", "generating"]),
    ).with_for_update())
    if not build:
        raise HTTPException(status_code=409, detail="Only queued or generating builds can be cancelled")
    now = datetime.now(timezone.utc)
    build.cancel_requested_at = now
    if build.status == "queued":
        build.status = "cancelled"
        build.completed_at = now
        build.progress_percent = 0
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=user.id,
        event_type="project.build.cancel_requested",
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
        files = list(await session.scalars(select(ProjectFile).where(
            ProjectFile.build_id == build.id,
            ProjectFile.organisation_id == organisation_id,
        ).order_by(ProjectFile.path)))
        events = await _build_events(session, build.id, organisation_id)
        verifications = list(await session.scalars(select(BuildVerification).where(
            BuildVerification.build_id == build.id,
            BuildVerification.organisation_id == organisation_id,
        ).order_by(BuildVerification.created_at.desc())))
        deployments = list(await session.scalars(select(ProjectDeployment).where(
            ProjectDeployment.build_id == build.id,
            ProjectDeployment.organisation_id == organisation_id,
        ).order_by(ProjectDeployment.created_at.desc())))
        response.append(BuildWithFiles.model_validate({
            **build.__dict__, "files": files, "events": events,
            "verifications": verifications, "deployments": deployments,
        }))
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
    brief = await session.scalar(select(ProjectBrief).where(
        ProjectBrief.id == build.brief_id,
        ProjectBrief.organisation_id == organisation_id,
    ))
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
        await dispatcher.enqueue(build.id, organisation_id)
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


@router.post("/{project_id}/builds/{build_id}/verify", response_model=VerificationRead, status_code=status.HTTP_202_ACCEPTED)
async def verify_build(
    project_id: UUID,
    build_id: UUID,
    organisation_id: UUID,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("projects.update")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> BuildVerification:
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
    if build.status != "ready":
        raise HTTPException(status_code=409, detail="Only a ready build can be verified")
    verification = BuildVerification(
        organisation_id=organisation_id,
        build_id=build_id,
        command=["npm", "run", "test"],
        status="queued",
        created_by_user_id=user.id,
    )
    session.add(verification)
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=user.id,
        event_type="project.build.verification_queued",
        resource_type="build_verification",
        resource_id=str(verification.id),
    ))
    await session.commit()
    await session.refresh(verification)
    dispatcher = VerificationDispatcher(get_settings().redis_url)
    try:
        await dispatcher.enqueue(verification.id, organisation_id)
    except Exception:
        verification.status = "failed"
        verification.error_category = "dispatch_failed"
        verification.completed_at = datetime.now(timezone.utc)
        session.add(AuditEvent(
            organisation_id=organisation_id,
            actor_user_id=user.id,
            event_type="project.build.verification_dispatch_failed",
            resource_type="build_verification",
            resource_id=str(verification.id),
        ))
        await session.commit()
        raise HTTPException(status_code=503, detail="Verification dispatch failed")
    finally:
        await dispatcher.close()
    return verification


@router.get("/{project_id}/builds/{build_id}/verifications", response_model=list[VerificationRead])
async def list_build_verifications(
    project_id: UUID,
    build_id: UUID,
    organisation_id: UUID,
    membership: Membership = Depends(require_permission("projects.read")),
    session: AsyncSession = Depends(get_session),
) -> list[BuildVerification]:
    del membership
    build = await session.scalar(select(ProjectBuild.id).where(
        ProjectBuild.id == build_id,
        ProjectBuild.project_id == project_id,
        ProjectBuild.organisation_id == organisation_id,
    ))
    if not build:
        raise HTTPException(status_code=404, detail="Build not found")
    return list(await session.scalars(
        select(BuildVerification).where(
            BuildVerification.build_id == build_id,
            BuildVerification.organisation_id == organisation_id,
        ).order_by(BuildVerification.created_at.desc())
    ))


@router.post("/{project_id}/deployments", response_model=DeploymentRead, status_code=status.HTTP_202_ACCEPTED)
async def queue_deployment(
    project_id: UUID,
    organisation_id: UUID,
    payload: DeploymentRequest,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("projects.update")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> ProjectDeployment:
    del membership
    build = await session.scalar(select(ProjectBuild).where(
        ProjectBuild.project_id == project_id,
        ProjectBuild.organisation_id == organisation_id,
        ProjectBuild.status == "ready",
    ).order_by(ProjectBuild.revision.desc()))
    if not build:
        raise HTTPException(status_code=409, detail="A ready build is required before deployment")
    deployment = ProjectDeployment(
        organisation_id=organisation_id,
        project_id=project_id,
        build_id=build.id,
        environment=payload.environment,
        status="queued",
        requested_by_user_id=user.id,
    )
    session.add(deployment)
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=user.id,
        event_type="project.deployment.queued",
        resource_type="project_deployment",
        resource_id=str(deployment.id),
    ))
    await session.commit()
    await session.refresh(deployment)
    if payload.environment == "production":
        return deployment
    dispatcher = DeploymentDispatcher(get_settings().redis_url)
    try:
        await dispatcher.enqueue(deployment.id, organisation_id)
    except Exception:
        deployment.status = "failed"
        deployment.error_category = "dispatch_failed"
        session.add(AuditEvent(
            organisation_id=organisation_id,
            actor_user_id=user.id,
            event_type="project.deployment.dispatch_failed",
            resource_type="project_deployment",
            resource_id=str(deployment.id),
        ))
        await session.commit()
        raise HTTPException(status_code=503, detail="Deployment dispatch failed")
    finally:
        await dispatcher.close()
    return deployment


@router.post("/{project_id}/deployments/{deployment_id}/approve", response_model=DeploymentRead, status_code=status.HTTP_202_ACCEPTED)
async def approve_deployment(
    project_id: UUID,
    deployment_id: UUID,
    organisation_id: UUID,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("memberships.manage")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> ProjectDeployment:
    del membership
    deployment = await session.scalar(select(ProjectDeployment).where(
        ProjectDeployment.id == deployment_id,
        ProjectDeployment.project_id == project_id,
        ProjectDeployment.organisation_id == organisation_id,
        ProjectDeployment.environment == "production",
        ProjectDeployment.status == "queued",
    ).with_for_update())
    if not deployment:
        raise HTTPException(status_code=404, detail="Production deployment request not found")
    deployment.approved_by_user_id = user.id
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=user.id,
        event_type="project.deployment.approved",
        resource_type="project_deployment",
        resource_id=str(deployment.id),
    ))
    await session.commit()
    await session.refresh(deployment)
    dispatcher = DeploymentDispatcher(get_settings().redis_url)
    try:
        await dispatcher.enqueue(deployment.id, organisation_id)
    except Exception:
        deployment.approved_by_user_id = None
        session.add(AuditEvent(
            organisation_id=organisation_id,
            actor_user_id=user.id,
            event_type="project.deployment.approval_dispatch_failed",
            resource_type="project_deployment",
            resource_id=str(deployment.id),
        ))
        await session.commit()
        raise HTTPException(status_code=503, detail="Deployment dispatch failed")
    finally:
        await dispatcher.close()
    return deployment


@router.get("/{project_id}/deployments", response_model=list[DeploymentRead])
async def list_deployments(
    project_id: UUID,
    organisation_id: UUID,
    membership: Membership = Depends(require_permission("projects.read")),
    session: AsyncSession = Depends(get_session),
) -> list[ProjectDeployment]:
    del membership
    return list(await session.scalars(select(ProjectDeployment).where(
        ProjectDeployment.project_id == project_id,
        ProjectDeployment.organisation_id == organisation_id,
    ).order_by(ProjectDeployment.created_at.desc())))


@router.post("/{project_id}/deployments/{deployment_id}/rollback", response_model=DeploymentRead)
async def rollback_deployment(
    project_id: UUID,
    deployment_id: UUID,
    organisation_id: UUID,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("projects.update")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> ProjectDeployment:
    del membership
    deployment = await session.scalar(select(ProjectDeployment).where(
        ProjectDeployment.id == deployment_id,
        ProjectDeployment.project_id == project_id,
        ProjectDeployment.organisation_id == organisation_id,
        ProjectDeployment.status == "active",
    ).with_for_update())
    if not deployment:
        raise HTTPException(status_code=409, detail="Only an active deployment can be rolled back")
    deployment.status = "rolling_back"
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=user.id,
        event_type="project.deployment.rollback_queued",
        resource_type="project_deployment",
        resource_id=str(deployment.id),
    ))
    await session.commit()
    await session.refresh(deployment)
    dispatcher = DeploymentRollbackDispatcher(get_settings().redis_url)
    try:
        await dispatcher.enqueue(deployment.id, organisation_id)
    except Exception:
        deployment.status = "active"
        deployment.error_category = "rollback_dispatch_failed"
        await session.commit()
        raise HTTPException(status_code=503, detail="Rollback dispatch failed")
    finally:
        await dispatcher.close()
    return deployment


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
    return await _build_events(session, build_id, organisation_id)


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


@router.get("/{project_id}/builds/{build_id}/files/{file_id}/versions", response_model=list[ProjectFileVersionRead])
async def list_project_file_versions(
    project_id: UUID,
    build_id: UUID,
    file_id: UUID,
    organisation_id: UUID,
    membership: Membership = Depends(require_permission("projects.read")),
    session: AsyncSession = Depends(get_session),
) -> list[ProjectFileVersion]:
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
    return list(await session.scalars(
        select(ProjectFileVersion)
        .where(ProjectFileVersion.file_id == file_id, ProjectFileVersion.organisation_id == organisation_id)
        .order_by(ProjectFileVersion.version.desc())
    ))


@router.patch("/{project_id}/builds/{build_id}/files/{file_id}", response_model=ProjectFileRead)
async def update_project_file(
    project_id: UUID,
    build_id: UUID,
    file_id: UUID,
    organisation_id: UUID,
    payload: ProjectFileUpdate,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("projects.update")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> ProjectFile:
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
        ).with_for_update()
    )
    if not project_file:
        raise HTTPException(status_code=404, detail="Project file not found")
    build = await session.scalar(select(ProjectBuild).where(
        ProjectBuild.id == build_id,
        ProjectBuild.organisation_id == organisation_id,
    ))
    if not build or build.status != "ready":
        raise HTTPException(status_code=409, detail="Only files in a ready build can be edited")
    try:
        safe_path = safe_project_path(project_file.path)
    except BuildGenerationError as exc:
        raise HTTPException(status_code=422, detail="Project file path is unsafe") from exc
    content = payload.content.encode("utf-8")
    digest = sha256(content).hexdigest()
    latest = await session.scalar(
        select(func.max(ProjectFileVersion.version)).where(
            ProjectFileVersion.file_id == file_id,
            ProjectFileVersion.organisation_id == organisation_id,
        )
    )
    version = (latest or 0) + 1
    storage_key = f"projects/{organisation_id}/{project_id}/{build_id}/versions/{version}/{safe_path}"
    content_type = project_file.content_type or "text/plain; charset=utf-8"
    SkillPackageStorage().put(storage_key, content, content_type)
    session.add(ProjectFileVersion(
        organisation_id=organisation_id,
        file_id=file_id,
        version=version,
        storage_key=storage_key,
        content_type=content_type,
        size_bytes=len(content),
        sha256=digest,
        created_by_user_id=user.id,
    ))
    project_file.storage_key = storage_key
    project_file.size_bytes = len(content)
    project_file.sha256 = digest
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=user.id,
        event_type="project.file.updated",
        resource_type="project_file",
        resource_id=str(file_id),
    ))
    await session.commit()
    await session.refresh(project_file)
    return project_file


@router.get("/{project_id}/builds/{build_id}/package")
async def package_project_build(
    project_id: UUID,
    build_id: UUID,
    organisation_id: UUID,
    membership: Membership = Depends(require_permission("projects.read")),
    session: AsyncSession = Depends(get_session),
) -> Response:
    del membership
    build = await session.scalar(select(ProjectBuild).where(
        ProjectBuild.id == build_id,
        ProjectBuild.project_id == project_id,
        ProjectBuild.organisation_id == organisation_id,
    ))
    if not build:
        raise HTTPException(status_code=404, detail="Build not found")
    files = list(await session.scalars(
        select(ProjectFile).where(ProjectFile.build_id == build_id, ProjectFile.organisation_id == organisation_id)
        .order_by(ProjectFile.path)
    ))
    archive = BytesIO()
    total = 0
    try:
        with ZipFile(archive, "w", ZIP_DEFLATED) as zipped:
            for project_file in files:
                try:
                    path = safe_project_path(project_file.path)
                except BuildGenerationError as exc:
                    raise HTTPException(status_code=422, detail="Project file path is unsafe") from exc
                content = SkillPackageStorage().read(project_file.storage_key)
                total += len(content)
                if total > 25 * 1024 * 1024:
                    raise HTTPException(status_code=413, detail="Project package is too large")
                zipped.writestr(path, content)
    except HTTPException:
        raise
    session.add(AuditEvent(
        organisation_id=organisation_id,
        actor_user_id=session.info.get("user_id"),
        event_type="project.build.package_downloaded",
        resource_type="project_build",
        resource_id=str(build_id),
    ))
    await session.commit()
    filename = f"project-{project_id}-build-{build.revision}.zip"
    return Response(
        content=archive.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
