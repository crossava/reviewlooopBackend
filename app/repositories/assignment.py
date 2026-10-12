import uuid
from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import AssignmentStatus
from app.models import Assignment


async def count_done_by_member(
    session: AsyncSession, member_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, int]:
    query = (
        select(Assignment.member_id, func.count())
        .where(
            Assignment.member_id.in_(list(member_ids)), Assignment.status == AssignmentStatus.DONE
        )
        .group_by(Assignment.member_id)
    )
    return {member_id: count for member_id, count in (await session.execute(query)).all()}
