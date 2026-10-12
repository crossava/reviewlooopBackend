from collections.abc import AsyncIterator

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.deps import get_session
from app.main import create_app


async def test_health_returns_ok(client: AsyncClient) -> None:
    response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_unknown_path_is_json_404(client: AsyncClient) -> None:
    response = await client.get("/api/nope")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


async def test_health_is_200_when_database_unavailable() -> None:
    engine = create_async_engine("postgresql+asyncpg://nobody:nobody@127.0.0.1:1/nothing")
    app = create_app()

    async def _broken_session() -> AsyncIterator[AsyncSession]:
        async with AsyncSession(engine) as session:
            yield session

    app.dependency_overrides[get_session] = _broken_session
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/health")
    finally:
        await engine.dispose()

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "unavailable"}


async def test_health_reports_database_ok(client: AsyncClient) -> None:
    response = await client.get("/api/health")

    assert response.json() == {"status": "ok", "database": "ok"}
