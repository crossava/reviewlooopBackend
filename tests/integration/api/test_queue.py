from datetime import datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.integration.api.helpers import Headers, accept_invite, add_member, create_campaign
from tests.integration.api.scenarios import (
    expire_lock,
    next_work,
    running_expert_campaign,
    running_p2p_campaign,
)


async def test_first_claim_gets_earliest_work_and_locks_it(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers)

    response = await next_work(client, running, 0)

    assert response.status_code == 200, response.text
    assignment = response.json()
    assert assignment["status"] == "in_progress"
    assert assignment["work"] == {
        "id": running.works[0]["id"],
        "title": "Работа 1",
        "kind": "url",
        "url": running.works[0]["url"],
        "file_name": None,
    }
    locked_at = datetime.fromisoformat(assignment["locked_at"])
    expires_at = datetime.fromisoformat(assignment["lock_expires_at"])
    assert expires_at - locked_at == timedelta(minutes=30)


async def test_claim_is_idempotent_while_lock_is_alive(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers)

    first = (await next_work(client, running, 0)).json()
    second = (await next_work(client, running, 0)).json()

    assert second["id"] == first["id"]
    assert second["locked_at"] == first["locked_at"]


async def test_two_experts_get_different_works(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers)

    first = (await next_work(client, running, 0)).json()
    second = (await next_work(client, running, 1)).json()

    assert first["work"]["id"] == running.works[0]["id"]
    assert second["work"]["id"] == running.works[1]["id"]


async def test_work_in_progress_is_not_given_to_second_expert(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers, works=1)
    await next_work(client, running, 0)

    response = await next_work(client, running, 1)

    assert response.status_code == 404
    assert response.json() == {"detail": "Очередь пуста"}


async def test_two_reviews_per_work_allows_exactly_two_experts(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(
        client, organizer_headers, works=1, experts=3, n_reviews_per_work=2
    )

    statuses = [(await next_work(client, running, n)).status_code for n in range(3)]

    assert statuses == [200, 200, 404]


async def test_expired_lock_returns_work_to_queue(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    running = await running_expert_campaign(client, organizer_headers, works=1)
    stale = (await next_work(client, running, 0)).json()
    await expire_lock(db_session, stale["id"])

    response = await next_work(client, running, 1)

    assert response.status_code == 200
    assert response.json()["work"]["id"] == running.works[0]["id"]


async def test_same_expert_can_reclaim_after_own_lock_expired(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    running = await running_expert_campaign(client, organizer_headers, works=1)
    stale = (await next_work(client, running, 0)).json()
    await expire_lock(db_session, stale["id"])

    again = (await next_work(client, running, 0)).json()

    assert again["id"] == stale["id"]
    assert again["locked_at"] > stale["locked_at"]


async def test_release_returns_work_and_next_claim_prefers_another(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers)
    first = (await next_work(client, running, 0)).json()

    released = await client.post(
        f"/api/assignments/{first['id']}/release", headers=running.reviewers[0]
    )
    mine = (await next_work(client, running, 0)).json()
    other = (await next_work(client, running, 1)).json()

    assert released.status_code == 204
    assert mine["work"]["id"] == running.works[1]["id"]
    assert other["work"]["id"] == running.works[0]["id"]


async def test_released_work_comes_back_when_nothing_else_is_left(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers, works=1)
    first = (await next_work(client, running, 0)).json()
    await client.post(f"/api/assignments/{first['id']}/release", headers=running.reviewers[0])

    again = await next_work(client, running, 0)

    assert again.status_code == 200
    assert again.json()["work"]["id"] == running.works[0]["id"]


async def test_cannot_release_someone_elses_assignment(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers)
    first = (await next_work(client, running, 0)).json()

    response = await client.post(
        f"/api/assignments/{first['id']}/release", headers=running.reviewers[1]
    )

    assert response.status_code == 404


async def test_queue_is_closed_before_start_and_after_finish(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    draft = await create_campaign(client, organizer_headers)
    member = await add_member(client, organizer_headers, draft["id"])
    reviewer = await accept_invite(client, member["invite_token"])
    running = await running_expert_campaign(client, organizer_headers)
    await client.post(f"/api/campaigns/{running.id}/finish", headers=organizer_headers)

    before_start = await client.post(f"/api/campaigns/{draft['id']}/queue/next", headers=reviewer)
    after_finish = await next_work(client, running, 0)

    assert (before_start.status_code, after_finish.status_code) == (409, 409)


async def test_queue_of_campaign_i_am_not_member_of_is_404(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    mine = await running_expert_campaign(client, organizer_headers)
    foreign = await running_expert_campaign(client, organizer_headers, title="Чужая")

    claim = await client.post(f"/api/campaigns/{foreign.id}/queue/next", headers=mine.reviewers[0])
    state = await client.get(f"/api/campaigns/{foreign.id}/queue", headers=mine.reviewers[0])
    organizer = await client.post(f"/api/campaigns/{mine.id}/queue/next", headers=organizer_headers)

    assert (claim.status_code, state.status_code, organizer.status_code) == (404, 404, 404)


async def test_queue_requires_token(client: AsyncClient, organizer_headers: Headers) -> None:
    running = await running_expert_campaign(client, organizer_headers)

    response = await client.post(f"/api/campaigns/{running.id}/queue/next")

    assert response.status_code == 401


async def test_queue_state_reports_progress(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers, works=3)
    url = f"/api/campaigns/{running.id}/queue"

    before = (await client.get(url, headers=running.reviewers[0])).json()
    current = (await next_work(client, running, 0)).json()
    during = (await client.get(url, headers=running.reviewers[0])).json()
    other = (await client.get(url, headers=running.reviewers[1])).json()

    assert before["current"] is None
    assert (before["done_count"], before["available_count"]) == (0, 3)
    assert before["campaign"]["id"] == running.id
    assert [c["title"] for c in before["campaign"]["criteria"]] == ["Полнота", "Оформление"]
    assert before["member"]["display_name"] == "Эксперт 1"
    assert during["current"]["id"] == current["id"]
    assert during["available_count"] == 2
    assert other["available_count"] == 2


async def test_p2p_queue_gives_only_assigned_works(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    running = await running_p2p_campaign(
        client, organizer_headers, db_session, students=3, assign={0: [1, 2], 1: [2], 2: []}
    )

    first = (await next_work(client, running, 0)).json()
    await client.post(f"/api/assignments/{first['id']}/release", headers=running.reviewers[0])
    state = (
        await client.get(f"/api/campaigns/{running.id}/queue", headers=running.reviewers[0])
    ).json()
    nothing = await next_work(client, running, 2)

    assert first["work"]["id"] == running.works[1]["id"]
    assert state["available_count"] == 2
    assert nothing.status_code == 404


async def test_p2p_same_work_can_be_reviewed_by_several_students_at_once(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    running = await running_p2p_campaign(
        client, organizer_headers, db_session, students=3, assign={0: [2], 1: [2], 2: [0]}
    )

    first = await next_work(client, running, 0)
    second = await next_work(client, running, 1)

    assert (first.status_code, second.status_code) == (200, 200)
    assert first.json()["work"]["id"] == second.json()["work"]["id"] == running.works[2]["id"]


async def test_reviewer_downloads_file_only_with_assignment(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers, works=1)
    uploaded = await client.post(
        f"/api/campaigns/{running.id}/works/upload",
        data={"title": "Файл"},
        files={"file": ("report.pdf", b"%PDF data", "application/pdf")},
        headers=organizer_headers,
    )
    file_work = uploaded.json()
    url = f"/api/works/{file_work['id']}/file"
    await next_work(client, running, 0)  # берёт «Работу 1»
    claimed = (await next_work(client, running, 1)).json()  # берёт файл

    with_assignment = await client.get(url, headers=running.reviewers[1])
    without_assignment = await client.get(url, headers=running.reviewers[0])

    assert claimed["work"]["id"] == file_work["id"]
    assert claimed["work"]["file_name"] == "report.pdf"
    assert with_assignment.status_code == 200
    assert with_assignment.content == b"%PDF data"
    assert without_assignment.status_code == 404
