import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import Conflict, NotFound, Unprocessable
from app.domain.enums import CampaignStatus
from app.dto.campaign import CampaignData, CampaignPatch, CriterionData
from app.models import Campaign, Reviewer
from app.repositories import campaign as campaign_repo
from app.repositories import work as work_repo

# Настройки, от которых зависят уже собранные оценки и выдачи: после старта не меняются.
_FROZEN_AFTER_START = frozenset(
    {"mode", "scale_min", "scale_max", "n_reviews_per_work", "lock_timeout_minutes"}
)


async def get_owned_campaign(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID
) -> Campaign:
    """Кампания организатора. Чужая и несуществующая неотличимы — обе NotFound."""
    campaign = await campaign_repo.get_campaign(session, campaign_id)
    if campaign is None or campaign.owner_id != owner.id:
        raise NotFound("Кампания не найдена")
    return campaign


async def create_campaign(session: AsyncSession, owner: Reviewer, data: CampaignData) -> Campaign:
    campaign = await campaign_repo.add_campaign(session, owner.id, data)
    await session.commit()
    return campaign


async def list_campaigns(session: AsyncSession, owner: Reviewer) -> Sequence[Campaign]:
    return await campaign_repo.list_campaigns_by_owner(session, owner.id)


async def update_campaign(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID, changes: CampaignPatch
) -> Campaign:
    campaign = await get_owned_campaign(session, owner, campaign_id)
    if campaign.status is not CampaignStatus.DRAFT and _FROZEN_AFTER_START & changes.keys():
        raise Conflict("После старта кампании можно менять только название и описание")

    scale_min = changes.get("scale_min", campaign.scale_min)
    scale_max = changes.get("scale_max", campaign.scale_max)
    if scale_min >= scale_max:
        raise Unprocessable("Минимум шкалы должен быть меньше максимума")

    for field, value in changes.items():
        setattr(campaign, field, value)

    await session.commit()
    return campaign


async def delete_campaign(session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID) -> None:
    campaign = await get_owned_campaign(session, owner, campaign_id)
    if campaign.status is not CampaignStatus.DRAFT:
        raise Conflict("Удалить можно только черновик кампании")
    await campaign_repo.delete_campaign(session, campaign)
    await session.commit()


async def replace_criteria(
    session: AsyncSession,
    owner: Reviewer,
    campaign_id: uuid.UUID,
    criteria: Sequence[CriterionData],
) -> Campaign:
    campaign = await get_owned_campaign(session, owner, campaign_id)
    if campaign.status is not CampaignStatus.DRAFT:
        raise Conflict("Критерии нельзя менять после старта кампании")
    await campaign_repo.replace_criteria(session, campaign, criteria)
    await session.commit()
    return campaign


async def start_campaign(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID
) -> Campaign:
    campaign = await get_owned_campaign(session, owner, campaign_id)
    if campaign.status is not CampaignStatus.DRAFT:
        raise Conflict("Кампания уже запущена")
    if not campaign.criteria:
        raise Conflict("Перед запуском задайте хотя бы один критерий оценки")
    if await work_repo.count_works(session, campaign.id) == 0:
        raise Conflict("Перед запуском добавьте хотя бы одну работу")

    campaign.status = CampaignStatus.ACTIVE
    campaign.started_at = datetime.now(UTC)
    await session.commit()
    return campaign


async def finish_campaign(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID
) -> Campaign:
    campaign = await get_owned_campaign(session, owner, campaign_id)
    if campaign.status is not CampaignStatus.ACTIVE:
        raise Conflict("Завершить можно только запущенную кампанию")
    campaign.status = CampaignStatus.FINISHED
    campaign.finished_at = datetime.now(UTC)
    await session.commit()
    return campaign
