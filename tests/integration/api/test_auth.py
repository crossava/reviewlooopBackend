from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_access_token
from app.domain.enums import Role
from app.models import Reviewer


async def _login(client: AsyncClient, name: str = "Мария Ивановна", secret: str | None = None):
    return await client.post(
        "/api/auth/organizer",
        json={"secret": secret or get_settings().organizer_secret, "name": name},
    )


async def test_organizer_login_returns_working_token(client: AsyncClient) -> None:
    response = await _login(client)

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["reviewer"]["display_name"] == "Мария Ивановна"
    assert body["reviewer"]["role"] == "organizer"

    me = await client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}
    )
    assert me.status_code == 200
    assert me.json() == body["reviewer"]


async def test_wrong_secret_is_401(client: AsyncClient) -> None:
    response = await _login(client, secret="не тот секрет")

    assert response.status_code == 401


async def test_same_name_logs_into_same_account(client: AsyncClient) -> None:
    first = (await _login(client)).json()["reviewer"]["id"]
    second = (await _login(client)).json()["reviewer"]["id"]
    other = (await _login(client, name="Пётр")).json()["reviewer"]["id"]

    assert first == second
    assert other != first


async def test_blank_name_is_422(client: AsyncClient) -> None:
    response = await _login(client, name="   ")

    assert response.status_code == 422


async def test_me_without_token_is_401(client: AsyncClient) -> None:
    response = await client.get("/api/auth/me")

    assert response.status_code == 401


async def test_non_organizer_cannot_use_organizer_endpoints(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    expert = Reviewer(display_name="Эксперт", role=Role.EXPERT)
    db_session.add(expert)
    await db_session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(expert.id)}"}

    listed = await client.get("/api/campaigns", headers=headers)
    created = await client.post(
        "/api/campaigns", json={"title": "Х", "mode": "expert"}, headers=headers
    )
    me = await client.get("/api/auth/me", headers=headers)

    assert (listed.status_code, created.status_code) == (403, 403)
    assert me.status_code == 200


async def test_me_with_garbage_token_is_401(client: AsyncClient) -> None:
    response = await client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"})

    assert response.status_code == 401
