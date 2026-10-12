import uuid
from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dto.campaign import CampaignData, CriterionData
from app.models import Campaign, Criterion


async def get_campaign(
    session: AsyncSession, campaign_id: uuid.UUID, *, for_update: bool = False
) -> Campaign | None:
    """for_update — взять строку под блокировку до конца транзакции (и перечитать её из БД)."""
    if not for_update:
        return await session.get(Campaign, campaign_id)
    return await session.get(Campaign, campaign_id, with_for_update=True, populate_existing=True)


async def is_owner(session: AsyncSession, *, campaign_id: uuid.UUID, owner_id: uuid.UUID) -> bool:
    query = select(Campaign.id).where(Campaign.id == campaign_id, Campaign.owner_id == owner_id)
    return (await session.execute(query)).first() is not None


async def list_campaigns_by_owner(session: AsyncSession, owner_id: uuid.UUID) -> Sequence[Campaign]:
    query = (
        select(Campaign)
        .where(Campaign.owner_id == owner_id)
        .order_by(Campaign.created_at.desc(), Campaign.id)
    )
    return (await session.execute(query)).scalars().all()


async def add_campaign(session: AsyncSession, owner_id: uuid.UUID, data: CampaignData) -> Campaign:
    campaign = Campaign(
        owner_id=owner_id,
        title=data.title,
        description=data.description,
        mode=data.mode,
        scale_min=data.scale_min,
        scale_max=data.scale_max,
        n_reviews_per_work=data.n_reviews_per_work,
        lock_timeout_minutes=data.lock_timeout_minutes,
        criteria=[],
    )
    session.add(campaign)
    await session.flush()
    return campaign


async def delete_campaign(session: AsyncSession, campaign: Campaign) -> None:
    await session.delete(campaign)
    await session.flush()


async def replace_criteria(
    session: AsyncSession, campaign: Campaign, criteria: Sequence[CriterionData]
) -> None:
    await session.execute(delete(Criterion).where(Criterion.campaign_id == campaign.id))
    session.add_all(
        Criterion(
            campaign_id=campaign.id,
            title=item.title,
            description=item.description,
            position=position,
        )
        for position, item in enumerate(criteria)
    )
    await session.flush()
    await session.refresh(campaign, ["criteria"])
