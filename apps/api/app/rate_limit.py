"""Redis-backed authentication rate limiting."""

from fastapi import HTTPException, Request, status
from redis.asyncio import Redis

from app.core.config import get_settings


async def enforce_auth_rate_limit(request: Request, subject: str) -> None:
    settings = get_settings()
    if not settings.auth_rate_limit_enabled:
        return
    client_host = request.client.host if request.client else "unknown"
    key = f"ai-workforce:auth-rate:{client_host}:{subject.lower().strip()}"
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, settings.auth_rate_limit_window_seconds)
        if count > settings.auth_rate_limit_max_attempts:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many authentication attempts",
                headers={"Retry-After": str(settings.auth_rate_limit_window_seconds)},
            )
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(status_code=503, detail="Authentication rate limiter unavailable") from error
    finally:
        await redis.aclose()
