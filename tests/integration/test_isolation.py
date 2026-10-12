"""Данные, закоммиченные в одном тесте, не должны быть видны следующему."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import Role
from app.models import Reviewer


async def _count_reviewers(session: AsyncSession) -> int:
    return (await session.execute(select(func.count()).select_from(Reviewer))).scalar_one()


async def test_commit_inside_test_is_visible_within_it(db_session: AsyncSession) -> None:
    db_session.add(Reviewer(display_name="Временный", role=Role.EXPERT))
    await db_session.commit()

    assert await _count_reviewers(db_session) == 1


async def test_commit_from_previous_test_is_not_visible(db_session: AsyncSession) -> None:
    assert await _count_reviewers(db_session) == 0
