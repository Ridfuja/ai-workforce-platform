import os
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.db import engine as app_engine
from app.main import app


DATABASE_URL = os.getenv("DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="DATABASE_URL is required for auth integration tests")


@pytest.fixture(autouse=True)
async def dispose_application_engine() -> None:
    yield
    await app_engine.dispose()


async def test_refresh_rotation_detects_reuse_and_revokes_family() -> None:
    email = f"auth-{uuid4()}@example.com"
    origin = "http://localhost:3000"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        registration = await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "A-strong-test-password-123!", "display_name": "Auth Test"},
        )
        assert registration.status_code == 201, registration.text

        login = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "A-strong-test-password-123!"},
        )
        assert login.status_code == 200, login.text
        old_refresh = client.cookies.get("refresh_token")
        old_csrf = client.cookies.get("csrf_token")
        assert old_refresh and old_csrf

        rotated = await client.post(
            "/api/v1/auth/refresh",
            headers={"Origin": origin, "X-CSRF-Token": old_csrf},
        )
        assert rotated.status_code == 200
        new_refresh = client.cookies.get("refresh_token")
        assert new_refresh and new_refresh != old_refresh

        replay_client = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            cookies={"refresh_token": old_refresh, "csrf_token": old_csrf},
        )
        try:
            replay = await replay_client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": origin, "X-CSRF-Token": old_csrf},
            )
            assert replay.status_code == 401
        finally:
            await replay_client.aclose()

        family_revoked = await client.get("/api/v1/me")
        assert family_revoked.status_code == 401


async def test_csrf_requires_matching_origin() -> None:
    email = f"csrf-{uuid4()}@example.com"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "A-strong-test-password-123!", "display_name": "CSRF Test"},
        )
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "A-strong-test-password-123!"},
        )
        assert login.status_code == 200, login.text
        csrf = client.cookies.get("csrf_token")
        response = await client.post(
            "/api/v1/auth/refresh",
            headers={"Origin": "https://evil.example", "X-CSRF-Token": csrf or ""},
        )
        assert response.status_code == 403
