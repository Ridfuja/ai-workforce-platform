from httpx import ASGITransport, AsyncClient

from app.main import app


async def test_health() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"


async def test_request_id_is_preserved_or_generated() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        preserved = await client.get("/health", headers={"X-Request-ID": "request-123"})
        generated = await client.get("/health", headers={"X-Request-ID": "\ninvalid"})
    assert preserved.headers["x-request-id"] == "request-123"
    assert len(generated.headers["x-request-id"]) == 36
