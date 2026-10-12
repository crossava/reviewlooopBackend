import random
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import Conflict, NotFound, Unprocessable
from app.domain.distribution import NotEnoughWorks, distribute_peer_reviews
from app.domain.enums import CampaignMode, CampaignStatus
from app.dto.campaign import CampaignData, CampaignPatch, CriterionData
from app.integrations.file_storage import LocalFileStorage
from app.models import Campaign, Reviewer
from app.repositories import assignment as assignment_repo
from app.repositories import campaign as campaign_repo
from app.repositories import reviewer as reviewer_repo
from app.repositories import work as work_repo

# Настройки, от которых зависят уже собранные оценки и выдачи: после старта не меняются.
_FROZEN_AFTER_START = frozenset(
    {"mode", "scale_min", "scale_max", "n_reviews_per_work", "lock_timeout_minutes"}
)


async def get_owned_campaign(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID, *, for_update: bool = False
) -> Campaign:
    """Кампания организатора. Чужая и несуществующая неотличимы — обе NotFound.

    Изменяющие операции передают for_update=True: проверка статуса и запись идут под блокировкой
    строки, поэтому, например, «старт» и «замена критериев» не могут пройти одновременно.
    """
    campaign = await campaign_repo.get_campaign(session, campaign_id, for_update=for_update)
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
    campaign = await get_owned_campaign(session, owner, campaign_id, for_update=True)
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


async def delete_campaign(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID, storage: LocalFileStorage
) -> None:
    campaign = await get_owned_campaign(session, owner, campaign_id, for_update=True)
    if campaign.status is not CampaignStatus.DRAFT:
        raise Conflict("Удалить можно только черновик кампании")
    file_paths = await work_repo.list_file_paths(session, campaign.id)
    await campaign_repo.delete_campaign(session, campaign)
    await session.commit()
    for path in file_paths:
        storage.delete(path)


async def replace_criteria(
    session: AsyncSession,
    owner: Reviewer,
    campaign_id: uuid.UUID,
    criteria: Sequence[CriterionData],
) -> Campaign:
    campaign = await get_owned_campaign(session, owner, campaign_id, for_update=True)
    if campaign.status is not CampaignStatus.DRAFT:
        raise Conflict("Критерии нельзя менять после старта кампании")
    await campaign_repo.replace_criteria(session, campaign, criteria)
    await session.commit()
    return campaign


async def _distribute_peer_reviews(session: AsyncSession, campaign: Campaign) -> None:
    """p2p: при старте каждому участнику назначаются N чужих работ (выдачи `pending`)."""
    members = await reviewer_repo.list_members(session, campaign.id)
    works = await work_repo.list_work_authors(session, campaign.id)
    member_ids = [member.id for member in members]

    # Кто кого проверяет, не должно выводиться из порядка загрузки работ.
    rng = random.Random()
    rng.shuffle(works)
    rng.shuffle(member_ids)

    try:
        plan = distribute_peer_reviews(works, member_ids, campaign.n_reviews_per_work)
    except NotEnoughWorks as exc:
        name = next(member.display_name for member in members if member.id == exc.reviewer)
        raise Conflict(
            f"Участнику «{name}» доступно только {exc.available} чужих работ, "
            f"а нужно {exc.required}. Добавьте работы или уменьшите число проверок."
        ) from exc

    await assignment_repo.add_assignments(
        session,
        campaign_id=campaign.id,
        pairs=(
            (work_id, member_id) for member_id, work_ids in plan.items() for work_id in work_ids
        ),
    )


async def start_campaign(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID
) -> Campaign:
    campaign = await get_owned_campaign(session, owner, campaign_id, for_update=True)
    if campaign.status is not CampaignStatus.DRAFT:
        raise Conflict("Кампания уже запущена")
    if not campaign.criteria:
        raise Conflict("Перед запуском задайте хотя бы один критерий оценки")
    works_count = await work_repo.count_works(session, campaign.id)
    if works_count == 0:
        raise Conflict("Перед запуском добавьте хотя бы одну работу")
    if campaign.mode is CampaignMode.P2P:
        if await work_repo.count_works_without_author(session, campaign.id):
            raise Conflict("В режиме peer-to-peer у каждой работы должен быть автор-участник")
        if works_count < campaign.n_reviews_per_work + 1:
            raise Conflict(
                f"Чтобы каждый проверил {campaign.n_reviews_per_work} чужих работ, "
                f"нужно минимум {campaign.n_reviews_per_work + 1} работ"
            )
        await _distribute_peer_reviews(session, campaign)

    campaign.status = CampaignStatus.ACTIVE
    campaign.started_at = datetime.now(UTC)
    await session.commit()
    return campaign


async def finish_campaign(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID
) -> Campaign:
    campaign = await get_owned_campaign(session, owner, campaign_id, for_update=True)
    if campaign.status is not CampaignStatus.ACTIVE:
        raise Conflict("Завершить можно только запущенную кампанию")
    campaign.status = CampaignStatus.FINISHED
    campaign.finished_at = datetime.now(UTC)
    await session.commit()
    return campaign
