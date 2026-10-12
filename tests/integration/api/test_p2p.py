import json
import uuid
from collections import Counter

from httpx import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Assignment, Work
from tests.integration.api.helpers import (
    Headers,
    add_url_work,
    create_campaign,
    put_criteria,
)
from tests.integration.api.scenarios import (
    Running,
    next_work,
    running_expert_campaign,
    running_p2p_campaign,
)


async def _queue_state(client: AsyncClient, running: Running, reviewer: int) -> dict:
    response = await client.get(
        f"/api/campaigns/{running.id}/queue", headers=running.reviewers[reviewer]
    )
    return response.json()


async def _review_everything(client: AsyncClient, running: Running, reviewer: int) -> list[str]:
    """Пройти очередь до конца, оставляя фидбек; вернуть id проверенных работ."""
    reviewed = []
    while (claimed := await next_work(client, running, reviewer)).status_code == 200:
        assignment = claimed.json()
        scores = [{"criterion_id": c["id"], "value": 4} for c in running.criteria]
        sent = await client.post(
            f"/api/assignments/{assignment['id']}/feedback",
            data={"scores": json.dumps(scores), "text": "Комментарий"},
            headers=running.reviewers[reviewer],
        )
        assert sent.status_code == 201, sent.text
        reviewed.append(assignment["work"]["id"])
    assert claimed.status_code == 404
    return reviewed


async def test_start_gives_every_student_n_foreign_works(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    running = await running_p2p_campaign(
        client, organizer_headers, db_session, students=4, n_reviews_per_work=2
    )

    states = [await _queue_state(client, running, n) for n in range(4)]
    total = (
        await db_session.execute(
            select(func.count())
            .select_from(Assignment)
            .where(Assignment.campaign_id == uuid.UUID(running.id))
        )
    ).scalar_one()

    assert [state["available_count"] for state in states] == [2, 2, 2, 2]
    assert total == 8


async def test_full_p2p_cycle_nobody_reviews_own_work_and_load_is_even(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    running = await running_p2p_campaign(
        client, organizer_headers, db_session, students=5, n_reviews_per_work=2
    )

    reviewed = [await _review_everything(client, running, n) for n in range(5)]

    for student, works in enumerate(reviewed):
        assert len(works) == len(set(works)) == 2
        assert running.works[student]["id"] not in works
    per_work = Counter(work for works in reviewed for work in works)
    assert sorted(per_work.values()) == [2, 2, 2, 2, 2]
    assert [(await _queue_state(client, running, n))["done_count"] for n in range(5)] == [2] * 5


async def test_distribution_differs_between_campaigns(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    """Порядок перемешивается: назначение не выводится из порядка загрузки работ."""
    pairings = set()
    for _ in range(6):
        running = await running_p2p_campaign(client, organizer_headers, db_session, students=6)
        first = (await next_work(client, running, 0)).json()["work"]["id"]
        pairings.add([work["id"] for work in running.works].index(first))

    assert len(pairings) > 1


async def test_start_fails_when_someone_lacks_foreign_works(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    campaign = await create_campaign(client, organizer_headers, mode="p2p", n_reviews_per_work=2)
    await put_criteria(client, organizer_headers, campaign["id"], ["Полнота"])
    works = [
        await add_url_work(client, organizer_headers, campaign["id"], author_name=f"Студент {n}")
        for n in range(3)
    ]
    # Один студент — автор двух работ из трёх: чужая работа у него всего одна.
    await db_session.execute(
        update(Work)
        .where(Work.id == uuid.UUID(works[1]["id"]))
        .values(author_member_id=uuid.UUID(works[0]["author_member_id"]))
    )
    await db_session.commit()

    response = await client.post(
        f"/api/campaigns/{campaign['id']}/start", headers=organizer_headers
    )

    assert response.status_code == 409
    assert "Студент 0" in response.json()["detail"]
    fetched = await client.get(f"/api/campaigns/{campaign['id']}", headers=organizer_headers)
    assert fetched.json()["status"] == "draft"
    assignments = (
        await db_session.execute(select(func.count()).select_from(Assignment))
    ).scalar_one()
    assert assignments == 0


async def test_expert_campaign_start_creates_no_assignments(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    await running_expert_campaign(client, organizer_headers)

    assignments = (
        await db_session.execute(select(func.count()).select_from(Assignment))
    ).scalar_one()

    assert assignments == 0


async def test_own_work_is_never_served_even_if_assigned_by_mistake(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    running = await running_p2p_campaign(
        client, organizer_headers, db_session, students=3, assign={0: [0], 1: [0], 2: []}
    )

    own = await next_work(client, running, 0)
    foreign = await next_work(client, running, 1)

    assert own.status_code == 404
    assert (await _queue_state(client, running, 0))["available_count"] == 0
    assert foreign.status_code == 200
