import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import WorkKind
from app.models import Work
from tests.integration.api.helpers import Headers, create_campaign, put_criteria


async def _seed_work(session: AsyncSession, campaign_id: str) -> None:
    session.add(
        Work(
            campaign_id=uuid.UUID(campaign_id),
            title="Отчёт",
            kind=WorkKind.URL,
            url="https://example.com/doc",
        )
    )
    await session.commit()


async def _started(client: AsyncClient, headers: Headers, session: AsyncSession) -> dict:
    campaign = await create_campaign(client, headers)
    await put_criteria(client, headers, campaign["id"], ["Полнота", "Оформление"])
    await _seed_work(session, campaign["id"])
    response = await client.post(f"/api/campaigns/{campaign['id']}/start", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def test_create_campaign_applies_defaults(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers, description="Осень 2026")

    assert campaign["status"] == "draft"
    assert campaign["mode"] == "expert"
    assert campaign["description"] == "Осень 2026"
    assert (campaign["scale_min"], campaign["scale_max"]) == (1, 5)
    assert campaign["n_reviews_per_work"] == 1
    assert campaign["lock_timeout_minutes"] == 30
    assert campaign["criteria"] == []
    assert campaign["started_at"] is None


async def test_create_requires_organizer_token(client: AsyncClient) -> None:
    response = await client.post("/api/campaigns", json={"title": "Х", "mode": "expert"})

    assert response.status_code == 401


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "   ", "mode": "expert"},
        {"title": "Шкала", "mode": "expert", "scale_min": 5, "scale_max": 5},
        {"title": "N", "mode": "p2p", "n_reviews_per_work": 0},
        {"title": "Режим", "mode": "voting"},
        {"title": "Lock", "mode": "expert", "lock_timeout_minutes": 0},
    ],
)
async def test_create_rejects_invalid_payload(
    client: AsyncClient, organizer_headers: Headers, payload: dict
) -> None:
    response = await client.post("/api/campaigns", json=payload, headers=organizer_headers)

    assert response.status_code == 422


async def test_list_returns_only_own_campaigns_newest_first(
    client: AsyncClient, organizer_headers: Headers, other_organizer_headers: Headers
) -> None:
    first = await create_campaign(client, organizer_headers, title="Первая")
    second = await create_campaign(client, organizer_headers, title="Вторая")
    await create_campaign(client, other_organizer_headers, title="Чужая")

    response = await client.get("/api/campaigns", headers=organizer_headers)

    assert response.status_code == 200
    assert {item["id"] for item in response.json()} == {first["id"], second["id"]}


@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [
        ("GET", "", None),
        ("PATCH", "", {"title": "Взлом"}),
        ("DELETE", "", None),
        ("PUT", "/criteria", {"criteria": [{"title": "Х"}]}),
        ("POST", "/start", None),
        ("POST", "/finish", None),
    ],
)
async def test_foreign_campaign_is_404(
    client: AsyncClient,
    organizer_headers: Headers,
    other_organizer_headers: Headers,
    method: str,
    suffix: str,
    body: dict | None,
) -> None:
    campaign = await create_campaign(client, organizer_headers)

    response = await client.request(
        method,
        f"/api/campaigns/{campaign['id']}{suffix}",
        json=body,
        headers=other_organizer_headers,
    )

    assert response.status_code == 404


async def test_unknown_campaign_is_404(client: AsyncClient, organizer_headers: Headers) -> None:
    response = await client.get(f"/api/campaigns/{uuid.uuid4()}", headers=organizer_headers)

    assert response.status_code == 404


async def test_put_criteria_sets_order_and_replaces_previous(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers)
    await put_criteria(client, organizer_headers, campaign["id"], ["Старый"])

    updated = await put_criteria(
        client, organizer_headers, campaign["id"], ["Полнота", "Оформление", "Выводы"]
    )

    assert [(c["title"], c["position"]) for c in updated["criteria"]] == [
        ("Полнота", 0),
        ("Оформление", 1),
        ("Выводы", 2),
    ]
    fetched = await client.get(f"/api/campaigns/{campaign['id']}", headers=organizer_headers)
    assert [c["title"] for c in fetched.json()["criteria"]] == ["Полнота", "Оформление", "Выводы"]


async def test_criteria_are_frozen_after_start(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    campaign = await _started(client, organizer_headers, db_session)

    response = await client.put(
        f"/api/campaigns/{campaign['id']}/criteria",
        json={"criteria": [{"title": "Новый"}]},
        headers=organizer_headers,
    )

    assert response.status_code == 409
    fetched = await client.get(f"/api/campaigns/{campaign['id']}", headers=organizer_headers)
    assert [c["title"] for c in fetched.json()["criteria"]] == ["Полнота", "Оформление"]


async def test_start_sets_status_and_timestamp(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    campaign = await _started(client, organizer_headers, db_session)

    assert campaign["status"] == "active"
    assert campaign["started_at"] is not None


async def test_start_without_criteria_is_409(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    campaign = await create_campaign(client, organizer_headers)
    await _seed_work(db_session, campaign["id"])

    response = await client.post(
        f"/api/campaigns/{campaign['id']}/start", headers=organizer_headers
    )

    assert response.status_code == 409


async def test_start_without_works_is_409(client: AsyncClient, organizer_headers: Headers) -> None:
    campaign = await create_campaign(client, organizer_headers)
    await put_criteria(client, organizer_headers, campaign["id"], ["Полнота"])

    response = await client.post(
        f"/api/campaigns/{campaign['id']}/start", headers=organizer_headers
    )

    assert response.status_code == 409


async def test_start_twice_is_409(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    campaign = await _started(client, organizer_headers, db_session)

    response = await client.post(
        f"/api/campaigns/{campaign['id']}/start", headers=organizer_headers
    )

    assert response.status_code == 409


async def test_settings_are_frozen_after_start_but_title_is_not(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    campaign = await _started(client, organizer_headers, db_session)
    url = f"/api/campaigns/{campaign['id']}"

    frozen = await client.patch(url, json={"scale_max": 10}, headers=organizer_headers)
    renamed = await client.patch(url, json={"title": "Новое имя"}, headers=organizer_headers)

    assert frozen.status_code == 409
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Новое имя"
    assert renamed.json()["scale_max"] == 5


async def test_patch_draft_updates_settings(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers)

    response = await client.patch(
        f"/api/campaigns/{campaign['id']}",
        json={"mode": "p2p", "n_reviews_per_work": 3, "scale_max": 10},
        headers=organizer_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["mode"], body["n_reviews_per_work"], body["scale_max"]) == ("p2p", 3, 10)
    assert body["title"] == campaign["title"]


async def test_patch_cannot_make_scale_inconsistent(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers)

    response = await client.patch(
        f"/api/campaigns/{campaign['id']}", json={"scale_min": 7}, headers=organizer_headers
    )

    assert response.status_code == 422


async def test_finish_only_from_active(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    draft = await create_campaign(client, organizer_headers)
    active = await _started(client, organizer_headers, db_session)

    from_draft = await client.post(
        f"/api/campaigns/{draft['id']}/finish", headers=organizer_headers
    )
    from_active = await client.post(
        f"/api/campaigns/{active['id']}/finish", headers=organizer_headers
    )

    assert from_draft.status_code == 409
    assert from_active.status_code == 200
    assert from_active.json()["status"] == "finished"
    assert from_active.json()["finished_at"] is not None


async def test_delete_draft_but_not_active(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    draft = await create_campaign(client, organizer_headers)
    active = await _started(client, organizer_headers, db_session)

    deleted = await client.delete(f"/api/campaigns/{draft['id']}", headers=organizer_headers)
    refused = await client.delete(f"/api/campaigns/{active['id']}", headers=organizer_headers)

    assert deleted.status_code == 204
    assert refused.status_code == 409
    gone = await client.get(f"/api/campaigns/{draft['id']}", headers=organizer_headers)
    assert gone.status_code == 404
