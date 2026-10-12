from httpx import AsyncClient

from tests.integration.api.helpers import Headers, accept_invite, add_member, create_campaign


async def test_invite_preview_is_public(client: AsyncClient, organizer_headers: Headers) -> None:
    campaign = await create_campaign(client, organizer_headers, title="Курсовые 2026")
    member = await add_member(client, organizer_headers, campaign["id"], "Иван Петрович")

    response = await client.get(f"/api/invites/{member['invite_token']}")

    assert response.status_code == 200
    assert response.json() == {
        "campaign_id": campaign["id"],
        "campaign_title": "Курсовые 2026",
        "campaign_mode": "expert",
        "campaign_status": "draft",
        "display_name": "Иван Петрович",
        "role": "expert",
        "joined": False,
    }


async def test_unknown_invite_is_404(client: AsyncClient) -> None:
    preview = await client.get("/api/invites/no-such-token")
    accepted = await client.post("/api/invites/no-such-token/accept", json={})

    assert (preview.status_code, accepted.status_code) == (404, 404)


async def test_accept_creates_account_with_member_role(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers, mode="p2p")
    member = await add_member(client, organizer_headers, campaign["id"], "Аня")

    response = await client.post(f"/api/invites/{member['invite_token']}/accept", json={})

    assert response.status_code == 200
    body = response.json()
    assert body["campaign_id"] == campaign["id"]
    assert body["reviewer"]["display_name"] == "Аня"
    assert body["reviewer"]["role"] == "student"

    me = await client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}
    )
    assert me.json() == body["reviewer"]
    preview = await client.get(f"/api/invites/{member['invite_token']}")
    assert preview.json()["joined"] is True
    members = await client.get(
        f"/api/campaigns/{campaign['id']}/members", headers=organizer_headers
    )
    assert members.json()[0]["joined_at"] is not None


async def test_accept_can_override_display_name(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers)
    member = await add_member(client, organizer_headers, campaign["id"], "Эксперт 1")

    response = await client.post(
        f"/api/invites/{member['invite_token']}/accept", json={"display_name": "  Иван Петрович "}
    )

    assert response.json()["reviewer"]["display_name"] == "Иван Петрович"


async def test_accepting_again_logs_into_same_account(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers)
    member = await add_member(client, organizer_headers, campaign["id"])
    url = f"/api/invites/{member['invite_token']}/accept"

    first = await client.post(url, json={})
    second = await client.post(url, json={"display_name": "Другое имя"})

    assert second.status_code == 200
    assert second.json()["reviewer"]["id"] == first.json()["reviewer"]["id"]
    assert second.json()["reviewer"]["display_name"] == first.json()["reviewer"]["display_name"]


async def test_my_campaigns_lists_only_memberships(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    mine = await create_campaign(client, organizer_headers, title="Моя")
    await create_campaign(client, organizer_headers, title="Чужая")
    member = await add_member(client, organizer_headers, mine["id"])
    headers = await accept_invite(client, member["invite_token"])

    response = await client.get("/api/my/campaigns", headers=headers)

    assert response.status_code == 200
    items = response.json()
    assert [item["campaign"]["title"] for item in items] == ["Моя"]
    assert items[0]["member_id"] == member["id"]
    assert items[0]["role"] == "expert"
    assert items[0]["done_count"] == 0


async def test_reviewer_token_cannot_manage_campaigns(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers)
    member = await add_member(client, organizer_headers, campaign["id"])
    headers = await accept_invite(client, member["invite_token"])

    listed = await client.get("/api/campaigns", headers=headers)
    read = await client.get(f"/api/campaigns/{campaign['id']}", headers=headers)
    members = await client.get(f"/api/campaigns/{campaign['id']}/members", headers=headers)

    assert (listed.status_code, read.status_code, members.status_code) == (403, 403, 403)


async def test_my_campaigns_requires_token(client: AsyncClient) -> None:
    response = await client.get("/api/my/campaigns")

    assert response.status_code == 401
