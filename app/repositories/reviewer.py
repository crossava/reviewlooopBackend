import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import Role
from app.models import Campaign, CampaignMember, Reviewer


async def get_reviewer(session: AsyncSession, reviewer_id: uuid.UUID) -> Reviewer | None:
    return await session.get(Reviewer, reviewer_id)


async def find_organizer_by_name(session: AsyncSession, display_name: str) -> Reviewer | None:
    query = (
        select(Reviewer)
        .where(Reviewer.role == Role.ORGANIZER, Reviewer.display_name == display_name)
        .order_by(Reviewer.created_at)
        .limit(1)
    )
    return (await session.execute(query)).scalar_one_or_none()


async def add_reviewer(session: AsyncSession, *, display_name: str, role: Role) -> Reviewer:
    reviewer = Reviewer(display_name=display_name, role=role)
    session.add(reviewer)
    await session.flush()
    return reviewer


async def get_member(
    session: AsyncSession, member_id: uuid.UUID, *, for_update: bool = False
) -> CampaignMember | None:
    if not for_update:
        return await session.get(CampaignMember, member_id)
    return await session.get(
        CampaignMember, member_id, with_for_update=True, populate_existing=True
    )


async def get_member_by_token(
    session: AsyncSession, invite_token: str, *, for_update: bool = False
) -> CampaignMember | None:
    query = select(CampaignMember).where(CampaignMember.invite_token == invite_token)
    if for_update:
        query = query.with_for_update()
    return (await session.execute(query)).scalar_one_or_none()


async def get_member_of_campaign(
    session: AsyncSession,
    *,
    campaign_id: uuid.UUID,
    reviewer_id: uuid.UUID,
    for_update: bool = False,
) -> CampaignMember | None:
    query = select(CampaignMember).where(
        CampaignMember.campaign_id == campaign_id, CampaignMember.reviewer_id == reviewer_id
    )
    if for_update:
        query = query.with_for_update().execution_options(populate_existing=True)
    return (await session.execute(query)).scalar_one_or_none()


async def list_memberships(
    session: AsyncSession, reviewer_id: uuid.UUID
) -> Sequence[tuple[CampaignMember, Campaign]]:
    query = (
        select(CampaignMember, Campaign)
        .join(Campaign, Campaign.id == CampaignMember.campaign_id)
        .where(CampaignMember.reviewer_id == reviewer_id)
        .order_by(Campaign.created_at.desc(), Campaign.id)
    )
    return [(member, campaign) for member, campaign in (await session.execute(query)).all()]


async def list_members(session: AsyncSession, campaign_id: uuid.UUID) -> Sequence[CampaignMember]:
    query = (
        select(CampaignMember)
        .where(CampaignMember.campaign_id == campaign_id)
        .order_by(CampaignMember.created_at, CampaignMember.id)
    )
    return (await session.execute(query)).scalars().all()


async def add_member(
    session: AsyncSession,
    *,
    campaign_id: uuid.UUID,
    role: Role,
    display_name: str,
    invite_token: str,
) -> CampaignMember:
    member = CampaignMember(
        campaign_id=campaign_id, role=role, display_name=display_name, invite_token=invite_token
    )
    session.add(member)
    await session.flush()
    return member


async def delete_member(session: AsyncSession, member: CampaignMember) -> None:
    await session.delete(member)
    await session.flush()
