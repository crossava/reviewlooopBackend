import asyncio

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import Conflict
from app.domain.enums import CampaignMode, CampaignStatus, Role
from app.dto.campaign import CampaignData, CriterionData
from app.models import Campaign, Criterion, Reviewer
from app.services import campaign as campaign_service


async def test_criteria_change_waits_for_concurrent_start_and_then_refuses(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as setup:
        owner = Reviewer(display_name="Организатор", role=Role.ORGANIZER)
        setup.add(owner)
        await setup.flush()
        campaign = await campaign_service.create_campaign(
            setup,
            owner,
            CampaignData(
                title="Гонка",
                description=None,
                mode=CampaignMode.EXPERT,
                scale_min=1,
                scale_max=5,
                n_reviews_per_work=1,
                lock_timeout_minutes=30,
            ),
        )
        await campaign_service.replace_criteria(
            setup, owner, campaign.id, [CriterionData(title="Исходный")]
        )

    async with session_factory() as starter, session_factory() as editor:
        # «Старт» в другой транзакции уже держит строку кампании.
        await starter.execute(select(Campaign).where(Campaign.id == campaign.id).with_for_update())

        edit = asyncio.create_task(
            campaign_service.replace_criteria(
                editor, owner, campaign.id, [CriterionData(title="Подмена")]
            )
        )
        _, pending = await asyncio.wait({edit}, timeout=0.5)
        assert edit in pending, "замена критериев не дождалась блокировки кампании"

        await starter.execute(
            update(Campaign).where(Campaign.id == campaign.id).values(status=CampaignStatus.ACTIVE)
        )
        await starter.commit()

        with pytest.raises(Conflict):
            await edit

    async with session_factory() as check:
        titles = (
            await check.execute(select(Criterion.title).where(Criterion.campaign_id == campaign.id))
        ).scalars()
        assert list(titles) == ["Исходный"]
