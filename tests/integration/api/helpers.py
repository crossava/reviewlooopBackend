from typing import Any

from httpx import AsyncClient

Headers = dict[str, str]


async def create_campaign(client: AsyncClient, headers: Headers, **overrides: Any) -> dict:
    payload = {"title": "Курсовые работы", "mode": "expert"} | overrides
    response = await client.post("/api/campaigns", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def put_criteria(
    client: AsyncClient, headers: Headers, campaign_id: str, titles: list[str]
) -> dict:
    response = await client.put(
        f"/api/campaigns/{campaign_id}/criteria",
        json={"criteria": [{"title": title} for title in titles]},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


async def add_url_work(
    client: AsyncClient, headers: Headers, campaign_id: str, **overrides: Any
) -> dict:
    payload = {"title": "Отчёт", "url": "https://docs.google.com/document/d/1"} | overrides
    response = await client.post(
        f"/api/campaigns/{campaign_id}/works", json=payload, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


async def add_member(
    client: AsyncClient, headers: Headers, campaign_id: str, display_name: str = "Эксперт"
) -> dict:
    response = await client.post(
        f"/api/campaigns/{campaign_id}/members",
        json={"display_name": display_name},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def start_campaign(client: AsyncClient, headers: Headers, campaign_id: str) -> dict:
    response = await client.post(f"/api/campaigns/{campaign_id}/start", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def accept_invite(client: AsyncClient, invite_token: str) -> Headers:
    response = await client.post(f"/api/invites/{invite_token}/accept", json={})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
