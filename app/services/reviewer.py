import hmac
import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import Conflict, NotFound, Unauthorized
from app.core.security import create_access_token, generate_invite_token
from app.domain.enums import CampaignMode, CampaignStatus, Role
from app.models import CampaignMember, Reviewer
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


def member_role_for(mode: CampaignMode) -> Role:
    return Role.STUDENT if mode is CampaignMode.P2P else Role.EXPERT


async def add_member(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID, *, display_name: str
) -> CampaignMember:
    """Добавить участника кампании и выпустить ему персональный инвайт."""
    campaign = await campaign_service.get_owned_campaign(session, owner, campaign_id)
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
    await campaign_service.get_owned_campaign(session, owner, member.campaign_id)
    if member.reviewer_id is not None:
        raise Conflict("Участник уже принял приглашение — удалить его нельзя")
    if await work_repo.is_author(session, member.id):
        raise Conflict("Участник — автор работы; сначала удалите работу")
    await reviewer_repo.delete_member(session, member)
    await session.commit()
