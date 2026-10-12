import hmac
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import Conflict, NotFound, Unauthorized
from app.core.security import create_access_token, generate_invite_token
from app.domain.enums import CampaignMode, CampaignStatus, Role
from app.dto.reviewer import InviteInfo, Membership
from app.models import Campaign, CampaignMember, Reviewer
from app.repositories import assignment as assignment_repo
from app.repositories import campaign as campaign_repo
from app.repositories import reviewer as reviewer_repo
from app.repositories import work as work_repo
from app.services import campaign as campaign_service


async def login_organizer(session: AsyncSession, *, secret: str, name: str) -> tuple[Reviewer, str]:
    """Вход организатора по общему секрету. Аккаунт — один на имя."""
    expected = get_settings().organizer_secret
    if not hmac.compare_digest(secret.encode(), expected.encode()):
        raise Unauthorized("Неверный секрет организатора")

    organizer = await reviewer_repo.find_organizer_by_name(session, name)
    if organizer is None:
        organizer = await reviewer_repo.add_reviewer(
            session, display_name=name, role=Role.ORGANIZER
        )
    await session.commit()
    return organizer, create_access_token(organizer.id)


async def get_reviewer(session: AsyncSession, reviewer_id: uuid.UUID) -> Reviewer:
    reviewer = await reviewer_repo.get_reviewer(session, reviewer_id)
    if reviewer is None:
        raise Unauthorized("Пользователь не найден")
    return reviewer


async def get_invite(session: AsyncSession, invite_token: str) -> InviteInfo:
    member = await reviewer_repo.get_member_by_token(session, invite_token)
    campaign = member and await campaign_repo.get_campaign(session, member.campaign_id)
    if member is None or campaign is None:
        raise NotFound("Приглашение не найдено")
    return InviteInfo(member=member, campaign=campaign)


async def accept_invite(
    session: AsyncSession, invite_token: str, *, display_name: str | None = None
) -> tuple[Reviewer, CampaignMember, str]:
    """Вход по персональной инвайт-ссылке.

    Первый вызов создаёт аккаунт проверяющего и привязывает его к участнику; повторные
    возвращают новый токен того же аккаунта — ссылка работает как учётные данные.
    """
    member = await reviewer_repo.get_member_by_token(session, invite_token, for_update=True)
    if member is None:
        raise NotFound("Приглашение не найдено")

    if member.reviewer_id is None:
        reviewer = await reviewer_repo.add_reviewer(
            session, display_name=display_name or member.display_name, role=member.role
        )
        member.reviewer_id = reviewer.id
        member.display_name = reviewer.display_name
        member.joined_at = datetime.now(UTC)
    else:
        reviewer = await get_reviewer(session, member.reviewer_id)
    await session.commit()
    return reviewer, member, create_access_token(reviewer.id)


async def list_my_memberships(session: AsyncSession, reviewer: Reviewer) -> Sequence[Membership]:
    rows = await reviewer_repo.list_memberships(session, reviewer.id)
    done = await assignment_repo.count_done_by_member(session, [member.id for member, _ in rows])
    return [
        Membership(member=member, campaign=campaign, done_count=done.get(member.id, 0))
        for member, campaign in rows
    ]


async def get_membership(
    session: AsyncSession, reviewer: Reviewer, campaign_id: uuid.UUID, *, for_update: bool = False
) -> tuple[CampaignMember, Campaign]:
    """Участник кампании для текущего пользователя; не участник — NotFound.

    for_update занимает строку участника: параллельные запросы одного проверяющего
    (двойной клик) выполняются по очереди.
    """
    member = await reviewer_repo.get_member_of_campaign(
        session, campaign_id=campaign_id, reviewer_id=reviewer.id, for_update=for_update
    )
    campaign = member and await campaign_repo.get_campaign(session, campaign_id)
    if member is None or campaign is None:
        raise NotFound("Кампания не найдена")
    return member, campaign


def member_role_for(mode: CampaignMode) -> Role:
    return Role.STUDENT if mode is CampaignMode.P2P else Role.EXPERT


async def add_member(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID, *, display_name: str
) -> CampaignMember:
    """Добавить участника кампании и выпустить ему персональный инвайт."""
    campaign = await campaign_service.get_owned_campaign(
        session, owner, campaign_id, for_update=True
    )
    if campaign.status is CampaignStatus.FINISHED:
        raise Conflict("Кампания завершена")
    if campaign.mode is CampaignMode.P2P and campaign.status is not CampaignStatus.DRAFT:
        # Работы в p2p распределяются один раз при старте — опоздавшему ничего бы не досталось.
        raise Conflict("В режиме peer-to-peer участники добавляются только до старта")
    member = await reviewer_repo.add_member(
        session,
        campaign_id=campaign.id,
        role=member_role_for(campaign.mode),
        display_name=display_name,
        invite_token=generate_invite_token(),
    )
    await session.commit()
    return member


async def list_members(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID
) -> Sequence[CampaignMember]:
    campaign = await campaign_service.get_owned_campaign(session, owner, campaign_id)
    return await reviewer_repo.list_members(session, campaign.id)


async def remove_member(session: AsyncSession, owner: Reviewer, member_id: uuid.UUID) -> None:
    member = await reviewer_repo.get_member(session, member_id)
    if member is None:
        raise NotFound("Участник не найден")
    await campaign_service.get_owned_campaign(session, owner, member.campaign_id, for_update=True)
    # Перечитываем под блокировкой: участник мог принять инвайт, пока шёл запрос.
    member = await reviewer_repo.get_member(session, member_id, for_update=True)
    if member is None:
        raise NotFound("Участник не найден")
    if member.reviewer_id is not None:
        raise Conflict("Участник уже принял приглашение — удалить его нельзя")
    if await work_repo.is_author(session, member.id):
        raise Conflict("Участник — автор работы; сначала удалите работу")
    await reviewer_repo.delete_member(session, member)
    await session.commit()
