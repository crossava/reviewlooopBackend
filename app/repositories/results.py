import uuid
from datetime import datetime

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import AssignmentStatus
from app.models import Assignment, CampaignMember, Feedback


async def list_reviews(
    session: AsyncSession, campaign_id: uuid.UUID
) -> list[tuple[Feedback, uuid.UUID, str]]:
    """Отзывы кампании по времени: (фидбек с оценками, работа, имя проверяющего)."""
    query = (
        select(Feedback, Assignment.work_id, CampaignMember.display_name)
        .join(Assignment, Assignment.id == Feedback.assignment_id)
        .join(CampaignMember, CampaignMember.id == Assignment.member_id)
        .where(Assignment.campaign_id == campaign_id)
        .order_by(Feedback.created_at, Feedback.id)
    )
    return [(feedback, work_id, name) for feedback, work_id, name in await session.execute(query)]


async def count_assignments(
    session: AsyncSession, campaign_id: uuid.UUID, *, lock_cutoff: datetime
) -> tuple[int, int]:
    """Всего выдач в кампании и сколько из них сейчас в работе (lock ещё жив)."""
    in_progress = and_(
        Assignment.status == AssignmentStatus.IN_PROGRESS, Assignment.locked_at > lock_cutoff
    )
    query = select(func.count(), func.count().filter(in_progress)).where(
        Assignment.campaign_id == campaign_id
    )
    total, live = (await session.execute(query)).one()
    return total, live


async def count_members(session: AsyncSession, campaign_id: uuid.UUID) -> tuple[int, int]:
    """Всего участников и сколько из них приняли приглашение."""
    query = select(
        func.count(), func.count().filter(CampaignMember.reviewer_id.is_not(None))
    ).where(CampaignMember.campaign_id == campaign_id)
    total, joined = (await session.execute(query)).one()
    return total, joined
