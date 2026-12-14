from httpx import ASGITransport, AsyncClient

from app.main import app


async def test_readiness_route_exists() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/ready")
    assert response.status_code in {200, 503}
