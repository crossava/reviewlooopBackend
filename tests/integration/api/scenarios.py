"""Готовые сценарии: запущенная кампания с работами и вошедшими проверяющими."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Assignment
from tests.integration.api.helpers import (
    Headers,
    accept_invite,
    add_member,
    add_url_work,
    create_campaign,
    put_criteria,
    start_campaign,
)


@dataclass
class Running:
    campaign: dict
    works: list[dict]
    members: list[dict]
    reviewers: list[Headers]

    @property
    def id(self) -> str:
        return self.campaign["id"]

    @property
    def criteria(self) -> list[dict]:
        return self.campaign["criteria"]


async def running_expert_campaign(
    client: AsyncClient,
    organizer: Headers,
    *,
    works: int = 2,
    experts: int = 2,
    criteria: tuple[str, ...] = ("Полнота", "Оформление"),
    **campaign_fields: Any,
) -> Running:
    campaign = await create_campaign(client, organizer, **campaign_fields)
    await put_criteria(client, organizer, campaign["id"], list(criteria))
    created_works = [
        await add_url_work(client, organizer, campaign["id"], title=f"Работа {n + 1}")
        for n in range(works)
    ]
    members = [
        await add_member(client, organizer, campaign["id"], f"Эксперт {n + 1}")
        for n in range(experts)
    ]
    started = await start_campaign(client, organizer, campaign["id"])
    reviewers = [await accept_invite(client, member["invite_token"]) for member in members]
    return Running(campaign=started, works=created_works, members=members, reviewers=reviewers)


async def running_p2p_campaign(
    client: AsyncClient,
    organizer: Headers,
    session: AsyncSession,
    *,
    students: int = 3,
    assign: dict[int, list[int]] | None = None,
    **campaign_fields: Any,
) -> Running:
    """p2p-кампания; `assign` («студент → индексы работ») заменяет автораспределение."""
    campaign = await create_campaign(client, organizer, mode="p2p", **campaign_fields)
    await put_criteria(client, organizer, campaign["id"], ["Полнота"])
    works = [
        await add_url_work(
            client,
            organizer,
            campaign["id"],
            title=f"Работа {n + 1}",
            author_name=f"Студент {n + 1}",
        )
        for n in range(students)
    ]
    listed = await client.get(f"/api/campaigns/{campaign['id']}/members", headers=organizer)
    by_id = {member["id"]: member for member in listed.json()}
    members = [by_id[work["author_member_id"]] for work in works]
    started = await start_campaign(client, organizer, campaign["id"])

    if assign is not None:
        campaign_id = uuid.UUID(campaign["id"])
        await session.execute(delete(Assignment).where(Assignment.campaign_id == campaign_id))
        for student, work_indexes in assign.items():
            for index in work_indexes:
                session.add(
                    Assignment(
                        campaign_id=campaign_id,
                        work_id=uuid.UUID(works[index]["id"]),
                        member_id=uuid.UUID(members[student]["id"]),
                    )
                )
                await session.flush()
        await session.commit()

    reviewers = [await accept_invite(client, member["invite_token"]) for member in members]
    return Running(campaign=started, works=works, members=members, reviewers=reviewers)


async def next_work(client: AsyncClient, running: Running, reviewer: int):
    return await client.post(
        f"/api/campaigns/{running.id}/queue/next", headers=running.reviewers[reviewer]
    )


async def expire_lock(session: AsyncSession, assignment_id: str, minutes_ago: int = 31) -> None:
    await session.execute(
        update(Assignment)
        .where(Assignment.id == uuid.UUID(assignment_id))
        .values(locked_at=datetime.now(UTC) - timedelta(minutes=minutes_ago))
    )
    await session.commit()
