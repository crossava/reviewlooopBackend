from httpx import AsyncClient

from tests.integration.api.helpers import Headers, add_member, add_url_work, create_campaign


async def test_add_member_to_expert_campaign_issues_invite(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers)

    member = await add_member(client, organizer_headers, campaign["id"], "Иван Петрович")

    assert member["display_name"] == "Иван Петрович"
    assert member["role"] == "expert"
    assert member["joined_at"] is None
    assert len(member["invite_token"]) >= 32


async def test_member_of_p2p_campaign_is_student(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers, mode="p2p")

    member = await add_member(client, organizer_headers, campaign["id"], "Аня")

    assert member["role"] == "student"


async def test_invite_tokens_differ_and_list_returns_members(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers)
    first = await add_member(client, organizer_headers, campaign["id"], "Первый")
    second = await add_member(client, organizer_headers, campaign["id"], "Второй")

    response = await client.get(
        f"/api/campaigns/{campaign['id']}/members", headers=organizer_headers
    )

    assert first["invite_token"] != second["invite_token"]
    assert response.status_code == 200
    assert [m["display_name"] for m in response.json()] == ["Первый", "Второй"]


async def test_members_of_foreign_campaign_are_404(
    client: AsyncClient, organizer_headers: Headers, other_organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers)
    member = await add_member(client, organizer_headers, campaign["id"])
    url = f"/api/campaigns/{campaign['id']}/members"

    listed = await client.get(url, headers=other_organizer_headers)
    added = await client.post(url, json={"display_name": "Х"}, headers=other_organizer_headers)
    removed = await client.delete(f"/api/members/{member['id']}", headers=other_organizer_headers)

    assert (listed.status_code, added.status_code, removed.status_code) == (404, 404, 404)


async def test_blank_member_name_is_422(client: AsyncClient, organizer_headers: Headers) -> None:
    campaign = await create_campaign(client, organizer_headers)

    response = await client.post(
        f"/api/campaigns/{campaign['id']}/members",
        json={"display_name": "  "},
        headers=organizer_headers,
    )

    assert response.status_code == 422


async def test_remove_member_who_has_not_joined(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers)
    member = await add_member(client, organizer_headers, campaign["id"])

    response = await client.delete(f"/api/members/{member['id']}", headers=organizer_headers)

    assert response.status_code == 204
    listed = await client.get(f"/api/campaigns/{campaign['id']}/members", headers=organizer_headers)
    assert listed.json() == []


async def test_cannot_remove_author_of_a_work(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers, mode="p2p")
    work = await add_url_work(client, organizer_headers, campaign["id"], author_name="Боря")

    response = await client.delete(
        f"/api/members/{work['author_member_id']}", headers=organizer_headers
    )

    assert response.status_code == 409
