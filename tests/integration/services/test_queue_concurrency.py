import asyncio
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import QueueEmpty
from app.domain.enums import CampaignMode, CampaignStatus, Role, WorkKind
from app.models import Campaign, CampaignMember, Criterion, Reviewer, Work
from app.services import queue as queue_service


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
