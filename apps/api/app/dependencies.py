from datetime import datetime, timezone
from uuid import UUID

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db import get_session
from app.models import AuditEvent, AuthSession, Membership, Permission, RolePermission, User
from app.security import decode_access_token


async def current_user(
    access_token: str | None = Cookie(default=None),
    session: AsyncSession = Depends(get_session),
) -> User:
    if not access_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    try:
        user_id, family_id = decode_access_token(access_token)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session") from exc
    session.info["user_id"] = user_id
    auth_session = await session.scalar(
        select(AuthSession).where(
            AuthSession.user_id == user_id,
            AuthSession.family_id == family_id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > datetime.now(timezone.utc),
        )
    )
    user = await session.get(User, user_id) if auth_session else None
    if not user or user.status != "active":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")
    return user


async def require_membership(
    organisation_id: UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Membership:
    membership = await session.scalar(
        select(Membership).where(
            Membership.organisation_id == organisation_id,
            Membership.user_id == user.id,
            Membership.status == "active",
        )
    )
    if not membership:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organisation access denied")
    session.info["organisation_id"] = organisation_id
    await session.execute(
        text("SELECT set_config('app.organisation_id', :organisation_id, true)"),
        {"organisation_id": str(organisation_id)},
    )
    return membership


def require_permission(permission_key: str):
    async def permission_dependency(
        organisation_id: UUID,
        user: User = Depends(current_user),
        membership: Membership = Depends(require_membership),
        session: AsyncSession = Depends(get_session),
    ) -> Membership:
        permission = await session.scalar(
            select(Permission)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == membership.role_id, Permission.key == permission_key)
        )
        if permission:
            return membership

        session.add(
            AuditEvent(
                organisation_id=organisation_id,
                actor_user_id=user.id,
                event_type="authorisation.denied",
                resource_type="permission",
                resource_id=permission_key,
            )
        )
        await session.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    return permission_dependency


async def require_csrf(
    csrf_cookie: str | None = Cookie(default=None, alias="csrf_token"),
    csrf_header: str | None = Header(default=None, alias="X-CSRF-Token"),
    origin: str | None = Header(default=None, alias="Origin"),
    referer: str | None = Header(default=None, alias="Referer"),
) -> None:
    if not csrf_cookie or not csrf_header or csrf_cookie != csrf_header:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF validation failed")
    expected_origin = get_settings().web_origin.rstrip("/")
    if origin:
        if origin.rstrip("/") != expected_origin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin validation failed")
    elif referer:
        from urllib.parse import urlsplit

        referer_origin = f"{urlsplit(referer).scheme}://{urlsplit(referer).netloc}".rstrip("/")
        if referer_origin != expected_origin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin validation failed")
    else:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin validation required")
