from httpx import AsyncClient

from app.core.config import get_settings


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


async def test_me_with_garbage_token_is_401(client: AsyncClient) -> None:
    response = await client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"})

    assert response.status_code == 401
