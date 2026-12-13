from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe
from uuid import UUID, uuid4

from fastapi import Cookie, Depends, FastAPI, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db import engine, get_session
from app.dependencies import current_user, require_csrf, require_membership, require_permission
from app.models import AuditEvent, AuthSession, Membership, Organisation, Project, Role, Task, User, Workspace
from app.schemas import (
    LoginRequest, OrganisationCreate, OrganisationRead, ProjectCreate, ProjectRead,
    TaskCreate, TaskRead, UserCreate, UserRead, WorkspaceRead,
)
from app.security import create_access_token, hash_password, hash_refresh_token, new_refresh_token, verify_password
from app.ai.routes import router as plan_router
from app.ai.gateway import ModelGateway
from app.ai.openai_provider import OpenAIProvider
from app.ai.approval_routes import router as approval_router
from app.skill_routes import router as skill_router
from app.brief_routes import router as brief_router
from app.build_routes import router as build_router

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await engine.dispose()


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.state.model_gateway = ModelGateway({
    "openai": OpenAIProvider(
        settings.openai_api_key,
        settings.openai_base_url,
        settings.openai_timeout_seconds,
        settings.openai_max_retries,
    )
}) if settings.openai_api_key else ModelGateway({})
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)
app.include_router(plan_router)
app.include_router(approval_router)
app.include_router(skill_router)
app.include_router(brief_router)
app.include_router(build_router)


def _set_auth_cookies(response: Response, user_id: UUID, family_id: UUID, refresh_token: str, csrf_token: str) -> None:
    cookie_options = {
        "secure": settings.cookie_secure,
        "samesite": settings.cookie_samesite,
        "max_age": 30 * 86400,
    }
    response.set_cookie("access_token", create_access_token(user_id, family_id), httponly=True, **cookie_options)
    response.set_cookie("refresh_token", refresh_token, httponly=True, **cookie_options)
    response.set_cookie("csrf_token", csrf_token, httponly=False, **cookie_options)


def _audit(session: AsyncSession, event_type: str, actor_user_id: UUID | None, resource_id: str) -> None:
    session.add(
        AuditEvent(
            actor_user_id=actor_user_id,
            event_type=event_type,
            resource_type="authentication",
            resource_id=resource_id,
        )
    )


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/auth/register", response_model=UserRead, status_code=201)
async def register(payload: UserCreate, session: AsyncSession = Depends(get_session)) -> User:
    existing = await session.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")
    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@app.post("/api/v1/auth/login", response_model=UserRead)
async def login(payload: LoginRequest, response: Response, session: AsyncSession = Depends(get_session)) -> User:
    user = await session.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    raw_refresh, refresh_hash = new_refresh_token()
    family_id = uuid4()
    session.add(
        AuthSession(
            user_id=user.id,
            family_id=family_id,
            token_hash=refresh_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
    )
    _audit(session, "authentication.login.succeeded", user.id, str(family_id))
    await session.commit()
    _set_auth_cookies(response, user.id, family_id, raw_refresh, token_urlsafe(32))
    return user


@app.post("/api/v1/auth/logout", status_code=204)
async def logout(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
    _: None = Depends(require_csrf),
) -> None:
    if refresh_token:
        auth_session = await session.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == hash_refresh_token(refresh_token),
                AuthSession.user_id == user.id,
            )
        )
        if auth_session:
            now = datetime.now(timezone.utc)
            await session.execute(
                update(AuthSession)
                .where(AuthSession.family_id == auth_session.family_id, AuthSession.revoked_at.is_(None))
                .values(revoked_at=now, revoked_reason="logout")
            )
            _audit(session, "authentication.logout", user.id, str(auth_session.family_id))
            await session.commit()
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token")
    response.delete_cookie("csrf_token")


@app.post("/api/v1/auth/refresh", response_model=UserRead)
async def refresh(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    session: AsyncSession = Depends(get_session),
    _: None = Depends(require_csrf),
) -> User:
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Refresh session required")
    auth_session = await session.scalar(
        select(AuthSession)
        .where(AuthSession.token_hash == hash_refresh_token(refresh_token))
        .with_for_update()
    )
    if not auth_session:
        raise HTTPException(status_code=401, detail="Invalid refresh session")
    now = datetime.now(timezone.utc)
    if auth_session.revoked_at is not None or auth_session.replaced_by_token_hash is not None:
        await session.execute(
            update(AuthSession)
            .where(AuthSession.family_id == auth_session.family_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now, revoked_reason="refresh_reuse")
        )
        _audit(session, "authentication.refresh.reuse_detected", auth_session.user_id, str(auth_session.family_id))
        await session.commit()
        raise HTTPException(status_code=401, detail="Refresh session reuse detected")
    if auth_session.expires_at <= now:
        auth_session.revoked_at = now
        auth_session.revoked_reason = "expired"
        await session.commit()
        raise HTTPException(status_code=401, detail="Invalid refresh session")
    user = await session.get(User, auth_session.user_id)
    if not user or user.status != "active":
        raise HTTPException(status_code=401, detail="Invalid refresh session")
    auth_session.revoked_at = datetime.now(timezone.utc)
    raw_refresh, refresh_hash = new_refresh_token()
    auth_session.replaced_by_token_hash = refresh_hash
    session.add(
        AuthSession(
            user_id=user.id,
            family_id=auth_session.family_id,
            token_hash=refresh_hash,
            expires_at=now + timedelta(days=30),
        )
    )
    _audit(session, "authentication.refresh.rotated", user.id, str(auth_session.family_id))
    await session.commit()
    _set_auth_cookies(response, user.id, auth_session.family_id, raw_refresh, token_urlsafe(32))
    return user


@app.get("/api/v1/me", response_model=UserRead)
async def me(user: User = Depends(current_user)) -> User:
    return user


@app.post("/api/v1/organisations", response_model=OrganisationRead, status_code=201)
async def create_organisation(
    payload: OrganisationCreate,
    user: User = Depends(current_user),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> Organisation:
    slug = payload.name.lower().strip().replace(" ", "-")
    organisation = Organisation(name=payload.name.strip(), slug=slug)
    session.add(organisation)
    await session.flush()
    owner_role = await session.scalar(select(Role).where(Role.key == "organisation_owner"))
    if not owner_role:
        owner_role = Role(key="organisation_owner", name="Organisation Owner")
        session.add(owner_role)
        await session.flush()
    session.add(Membership(organisation_id=organisation.id, user_id=user.id, role_id=owner_role.id))
    await session.commit()
    await session.refresh(organisation)
    return organisation


@app.get("/api/v1/organisations", response_model=list[OrganisationRead])
async def list_organisations(
    user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> list[Organisation]:
    result = await session.scalars(
        select(Organisation).join(Membership).where(Membership.user_id == user.id, Membership.status == "active")
    )
    return list(result)


@app.get("/api/v1/workspaces", response_model=list[WorkspaceRead])
async def list_workspaces(
    organisation_id: UUID,
    membership: Membership = Depends(require_permission("workspaces.read")),
    session: AsyncSession = Depends(get_session),
) -> list[Workspace]:
    del membership
    return list(await session.scalars(select(Workspace).where(Workspace.is_active.is_(True))))


@app.post("/api/v1/projects", response_model=ProjectRead, status_code=201)
async def create_project(
    payload: ProjectCreate,
    organisation_id: UUID,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("projects.create")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> Project:
    del membership
    project = Project(organisation_id=organisation_id, owner_user_id=user.id, **payload.model_dump())
    session.add(project)
    await session.flush()
    await session.refresh(project)
    await session.commit()
    return project


@app.get("/api/v1/projects", response_model=list[ProjectRead])
async def list_projects(
    organisation_id: UUID,
    membership: Membership = Depends(require_permission("projects.read")),
    session: AsyncSession = Depends(get_session),
) -> list[Project]:
    del membership
    return list(await session.scalars(select(Project).where(Project.organisation_id == organisation_id)))


@app.post("/api/v1/tasks", response_model=TaskRead, status_code=201)
async def create_task(
    payload: TaskCreate,
    organisation_id: UUID,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_permission("tasks.create")),
    _: None = Depends(require_csrf),
    session: AsyncSession = Depends(get_session),
) -> Task:
    del membership
    project = await session.scalar(
        select(Project).where(Project.id == payload.project_id, Project.organisation_id == organisation_id)
    )
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    task = Task(organisation_id=organisation_id, creator_user_id=user.id, **payload.model_dump())
    session.add(task)
    await session.flush()
    await session.refresh(task)
    await session.commit()
    return task


@app.get("/api/v1/tasks", response_model=list[TaskRead])
async def list_tasks(
    organisation_id: UUID,
    membership: Membership = Depends(require_permission("tasks.read")),
    session: AsyncSession = Depends(get_session),
) -> list[Task]:
    del membership
    return list(await session.scalars(select(Task).where(Task.organisation_id == organisation_id)))


@app.get("/api/v1/dashboard")
async def dashboard(
    organisation_id: UUID,
    membership: Membership = Depends(require_permission("projects.read")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, int]:
    del membership
    projects = await session.scalar(select(func.count(Project.id)).where(Project.organisation_id == organisation_id))
    tasks = await session.scalar(select(func.count(Task.id)).where(Task.organisation_id == organisation_id))
    return {"projects": projects or 0, "tasks": tasks or 0}
