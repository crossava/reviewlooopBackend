import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import Role
from app.models import Reviewer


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
