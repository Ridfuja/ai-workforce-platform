from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

import jwt
from passlib.context import CryptContext

from app.core.config import get_settings

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def create_access_token(user_id: UUID, family_id: UUID) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "sid": str(family_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> tuple[UUID, UUID]:
    payload = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
    return UUID(payload["sub"]), UUID(payload["sid"])


def new_refresh_token() -> tuple[str, str]:
    raw = token_urlsafe(48)
    return raw, sha256(raw.encode()).hexdigest()


def hash_refresh_token(token: str) -> str:
    return sha256(token.encode()).hexdigest()
