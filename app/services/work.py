import uuid
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import Conflict, NotFound, Unprocessable
from app.core.security import generate_invite_token
from app.domain.enums import CampaignMode, CampaignStatus, Role, WorkKind
from app.dto.work import FileWorkData, UrlWorkData
from app.integrations.file_storage import LocalFileStorage
from app.models import Campaign, Reviewer, Work
from app.repositories import assignment as assignment_repo
from app.repositories import campaign as campaign_repo
from app.repositories import reviewer as reviewer_repo
from app.repositories import work as work_repo
from app.services import campaign as campaign_service


def _ensure_accepts_works(campaign: Campaign, author_name: str | None) -> None:
    if campaign.status is CampaignStatus.FINISHED:
        raise Conflict("Кампания завершена")
    if campaign.mode is CampaignMode.P2P:
        # Распределение p2p делается один раз при старте — поздняя работа осталась бы без проверок.
        if campaign.status is not CampaignStatus.DRAFT:
            raise Conflict("В режиме peer-to-peer работы добавляются только до старта")
        if not author_name:
            raise Unprocessable("В режиме peer-to-peer у работы должен быть указан автор")


async def _author_member_id(
    session: AsyncSession, campaign: Campaign, author_name: str | None
) -> uuid.UUID | None:
    """В p2p автор работы — участник-студент: ему же потом достанутся чужие работы."""
    if campaign.mode is not CampaignMode.P2P or not author_name:
        return None
    member = await reviewer_repo.add_member(
        session,
        campaign_id=campaign.id,
        role=Role.STUDENT,
        display_name=author_name,
        invite_token=generate_invite_token(),
    )
    return member.id


async def add_url_work(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID, data: UrlWorkData
) -> Work:
    campaign = await campaign_service.get_owned_campaign(
        session, owner, campaign_id, for_update=True
    )
    _ensure_accepts_works(campaign, data.author_name)
    work = await work_repo.add_work(
        session,
        campaign_id=campaign.id,
        title=data.title,
        kind=WorkKind.URL,
        url=data.url,
        author_name=data.author_name,
        author_member_id=await _author_member_id(session, campaign, data.author_name),
    )
    await session.commit()
    return work


async def add_file_work(
    session: AsyncSession,
    owner: Reviewer,
    campaign_id: uuid.UUID,
    data: FileWorkData,
    storage: LocalFileStorage,
) -> Work:
    campaign = await campaign_service.get_owned_campaign(
        session, owner, campaign_id, for_update=True
    )
    _ensure_accepts_works(campaign, data.author_name)

    stored = await storage.save(data.chunks, subdir="works", original_name=data.original_name)
    try:
        work = await work_repo.add_work(
            session,
            campaign_id=campaign.id,
            title=data.title,
            kind=WorkKind.FILE,
            file_path=stored.path,
            file_name=data.original_name,
            author_name=data.author_name,
            author_member_id=await _author_member_id(session, campaign, data.author_name),
        )
        await session.commit()
    except BaseException:
        storage.delete(stored.path)
        raise
    return work


async def list_works(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID
) -> Sequence[Work]:
    campaign = await campaign_service.get_owned_campaign(session, owner, campaign_id)
    return await work_repo.list_works(session, campaign.id)


async def _get_owned_work(
    session: AsyncSession, owner: Reviewer, work_id: uuid.UUID, *, for_update: bool = False
) -> tuple[Work, Campaign]:
    work = await work_repo.get_work(session, work_id)
    if work is None:
        raise NotFound("Работа не найдена")
    try:
        campaign = await campaign_service.get_owned_campaign(
            session, owner, work.campaign_id, for_update=for_update
        )
    except NotFound:
        raise NotFound("Работа не найдена") from None
    return work, campaign


async def delete_work(
    session: AsyncSession, owner: Reviewer, work_id: uuid.UUID, storage: LocalFileStorage
) -> None:
    work, campaign = await _get_owned_work(session, owner, work_id, for_update=True)
    if campaign.status is not CampaignStatus.DRAFT:
        raise Conflict("Удалять работы можно только до старта кампании")

    file_path = work.file_path
    author_member_id = work.author_member_id
    await work_repo.delete_work(session, work)
    if author_member_id is not None:
        author = await reviewer_repo.get_member(session, author_member_id)
        if author is not None and author.reviewer_id is None:
            await reviewer_repo.delete_member(session, author)
    await session.commit()
    if file_path:
        storage.delete(file_path)


async def get_work_file(
    session: AsyncSession, reviewer: Reviewer, work_id: uuid.UUID, storage: LocalFileStorage
) -> tuple[Path, str]:
    """Путь к файлу работы и имя для скачивания.

    Доступ — организатору-владельцу и проверяющему, который взял или уже проверил эту работу.
    """
    work = await work_repo.get_work(session, work_id)
    if work is None:
        raise NotFound("Работа не найдена")
    is_owner = await campaign_repo.is_owner(
        session, campaign_id=work.campaign_id, owner_id=reviewer.id
    )
    if not is_owner and not await assignment_repo.reviewer_has_assignment(
        session, work_id=work.id, reviewer_id=reviewer.id
    ):
        raise NotFound("Работа не найдена")
    if not work.file_path:
        raise NotFound("У работы нет файла")
    return storage.resolve(work.file_path), work.file_name or "work"
