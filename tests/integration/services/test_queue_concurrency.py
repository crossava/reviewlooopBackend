import asyncio
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import Conflict, QueueEmpty
from app.domain.enums import AssignmentStatus, CampaignMode, CampaignStatus, Role, WorkKind
from app.dto.feedback import FeedbackData, ScoreData
from app.integrations.file_storage import LocalFileStorage
from app.models import (
    Assignment,
    Campaign,
    CampaignMember,
    Criterion,
    Feedback,
    Reviewer,
    Work,
)
from app.services import feedback as feedback_service
from app.services import queue as queue_service
from app.services import reviewer as reviewer_service


async def _active_campaign(
    factory: async_sessionmaker[AsyncSession], *, works: int, experts: int
) -> tuple[Campaign, list[Reviewer]]:
    async with factory() as session:
        owner = Reviewer(display_name="Организатор", role=Role.ORGANIZER)
        session.add(owner)
        await session.flush()
        campaign = Campaign(
            owner_id=owner.id,
            title="Гонка за работами",
            mode=CampaignMode.EXPERT,
            status=CampaignStatus.ACTIVE,
            started_at=datetime.now(UTC),
        )
        session.add(campaign)
        await session.flush()
        session.add(Criterion(campaign_id=campaign.id, title="Полнота", position=0))
        for n in range(works):
            session.add(
                Work(
                    campaign_id=campaign.id,
                    title=f"Работа {n}",
                    kind=WorkKind.URL,
                    url=f"https://example.com/{n}",
                )
            )
        reviewers = []
        for n in range(experts):
            reviewer = Reviewer(display_name=f"Эксперт {n}", role=Role.EXPERT)
            session.add(reviewer)
            await session.flush()
            session.add(
                CampaignMember(
                    campaign_id=campaign.id,
                    reviewer_id=reviewer.id,
                    role=Role.EXPERT,
                    display_name=reviewer.display_name,
                    invite_token=f"token-{n}",
                )
            )
            reviewers.append(reviewer)
        await session.commit()
        return campaign, reviewers


async def _claim(factory: async_sessionmaker[AsyncSession], reviewer: Reviewer, campaign: Campaign):
    async with factory() as session:
        try:
            claimed = await queue_service.claim_next(session, reviewer, campaign.id)
        except QueueEmpty:
            return None
        return claimed.work.id


@pytest.mark.parametrize("attempt", range(5))
async def test_single_work_goes_to_exactly_one_of_concurrent_reviewers(
    session_factory: async_sessionmaker[AsyncSession], attempt: int
) -> None:
    campaign, reviewers = await _active_campaign(session_factory, works=1, experts=4)

    results = await asyncio.gather(*(_claim(session_factory, r, campaign) for r in reviewers))

    assert sum(result is not None for result in results) == 1


async def test_concurrent_reviewers_get_distinct_works(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    campaign, reviewers = await _active_campaign(session_factory, works=5, experts=5)

    results = await asyncio.gather(*(_claim(session_factory, r, campaign) for r in reviewers))

    claimed = [result for result in results if result is not None]
    assert len(claimed) == len(set(claimed))
    # SKIP LOCKED может оставить кого-то без работы в этот заход, но двойных выдач быть не должно.
    assert len(claimed) >= 1


async def _assignments(factory: async_sessionmaker[AsyncSession]) -> list[Assignment]:
    async with factory() as session:
        return list((await session.execute(select(Assignment))).scalars())


async def _with_scores(
    factory: async_sessionmaker[AsyncSession], campaign: Campaign, text: str = "Комментарий"
) -> FeedbackData:
    async with factory() as session:
        criteria = (
            await session.execute(select(Criterion.id).where(Criterion.campaign_id == campaign.id))
        ).scalars()
        return FeedbackData(
            scores=[ScoreData(criterion_id=criterion_id, value=4) for criterion_id in criteria],
            text=text,
        )


@pytest.mark.parametrize("attempt", range(5))
async def test_double_click_on_next_never_gives_one_reviewer_two_works(
    session_factory: async_sessionmaker[AsyncSession], attempt: int
) -> None:
    campaign, reviewers = await _active_campaign(session_factory, works=3, experts=1)
    reviewer = reviewers[0]

    results = await asyncio.gather(*(_claim(session_factory, reviewer, campaign) for _ in range(3)))

    assert len(set(results)) == 1, "параллельные запросы вернули разные работы"
    in_progress = [
        a for a in await _assignments(session_factory) if a.status is AssignmentStatus.IN_PROGRESS
    ]
    assert len(in_progress) == 1


async def test_feedback_waits_for_concurrent_claim_of_the_same_work(
    session_factory: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    campaign, reviewers = await _active_campaign(session_factory, works=1, experts=1)
    async with session_factory() as session:
        claimed = await queue_service.claim_next(session, reviewers[0], campaign.id)
    data = await _with_scores(session_factory, campaign)
    storage = LocalFileStorage(tmp_path, max_bytes=1024)

    async with session_factory() as claimer, session_factory() as submitter:
        # Другой проверяющий прямо сейчас перевыдаёт себе эту работу: строка работы занята.
        await claimer.execute(select(Work).where(Work.id == claimed.work.id).with_for_update())

        submit = asyncio.create_task(
            feedback_service.submit_feedback(
                submitter, reviewers[0], claimed.assignment.id, data, storage
            )
        )
        _, pending = await asyncio.wait({submit}, timeout=0.5)
        assert submit in pending, "фидбек не дождался блокировки работы — возможна вторая проверка"

        await claimer.commit()
        feedback = await submit

    assert feedback.assignment_id == claimed.assignment.id


async def test_concurrent_double_submit_stores_one_feedback(
    session_factory: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    campaign, reviewers = await _active_campaign(session_factory, works=1, experts=1)
    async with session_factory() as session:
        claimed = await queue_service.claim_next(session, reviewers[0], campaign.id)
    data = await _with_scores(session_factory, campaign)
    storage = LocalFileStorage(tmp_path, max_bytes=1024)

    async def submit() -> bool:
        async with session_factory() as session:
            try:
                await feedback_service.submit_feedback(
                    session, reviewers[0], claimed.assignment.id, data, storage
                )
            except Conflict:
                return False
            return True

    results = await asyncio.gather(submit(), submit(), submit())

    assert sorted(results) == [False, False, True]
    async with session_factory() as session:
        stored = (await session.execute(select(func.count()).select_from(Feedback))).scalar_one()
    assert stored == 1


async def test_remove_member_waits_for_concurrent_invite_accept_and_then_refuses(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as setup:
        owner = Reviewer(display_name="Организатор", role=Role.ORGANIZER)
        setup.add(owner)
        await setup.flush()
        campaign = Campaign(owner_id=owner.id, title="Инвайты", mode=CampaignMode.EXPERT)
        setup.add(campaign)
        await setup.flush()
        member = CampaignMember(
            campaign_id=campaign.id, role=Role.EXPERT, display_name="Эксперт", invite_token="t-1"
        )
        setup.add(member)
        await setup.commit()

    async with session_factory() as accepting, session_factory() as removing:
        # Участник прямо сейчас принимает инвайт: строка участника занята.
        locked = (
            await accepting.execute(
                select(CampaignMember).where(CampaignMember.id == member.id).with_for_update()
            )
        ).scalar_one()

        removal = asyncio.create_task(reviewer_service.remove_member(removing, owner, member.id))
        _, pending = await asyncio.wait({removal}, timeout=0.5)
        assert removal in pending

        account = Reviewer(display_name="Эксперт", role=Role.EXPERT)
        accepting.add(account)
        await accepting.flush()
        locked.reviewer_id = account.id
        await accepting.commit()

        with pytest.raises(Conflict):
            await removal
