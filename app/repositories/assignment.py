import uuid
from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import ColumnElement, Select, and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import AssignmentStatus
from app.models import Assignment, Campaign, CampaignMember, Work

# Сколько раз пробуем следующую работу, если после блокировки она оказалась уже занятой.
_MAX_CLAIM_ATTEMPTS = 20


def _is_live(cutoff: datetime) -> ColumnElement[bool]:
    """Выдача занимает место проверки: сделана или взята в работу с непротухшим lock."""
    return or_(
        Assignment.status == AssignmentStatus.DONE,
        and_(Assignment.status == AssignmentStatus.IN_PROGRESS, Assignment.locked_at > cutoff),
    )


def _available_works(campaign: Campaign, member_id: uuid.UUID, cutoff: datetime) -> Select:
    """Работы кампании, которые участник может взять: не своя, не проверена им, есть место."""
    live_count = (
        select(func.count())
        .select_from(Assignment)
        .where(Assignment.work_id == Work.id, _is_live(cutoff))
        .correlate(Work)
        .scalar_subquery()
    )
    taken_by_me = exists().where(
        Assignment.work_id == Work.id, Assignment.member_id == member_id, _is_live(cutoff)
    )
    return select(Work).where(
        Work.campaign_id == campaign.id,
        or_(Work.author_member_id.is_(None), Work.author_member_id != member_id),
        ~taken_by_me,
        live_count < campaign.n_reviews_per_work,
    )


async def _count_live(session: AsyncSession, work_id: uuid.UUID, cutoff: datetime) -> int:
    query = (
        select(func.count())
        .select_from(Assignment)
        .where(Assignment.work_id == work_id, _is_live(cutoff))
    )
    return (await session.execute(query)).scalar_one()


async def claim_next_work(
    session: AsyncSession, *, campaign: Campaign, member_id: uuid.UUID, cutoff: datetime
) -> Work | None:
    """Следующая свободная работа общего пула; её строка остаётся заблокированной до commit.

    Блокировка строки работы сериализует выдачу: `SKIP LOCKED` пропускает работы, которые прямо
    сейчас берёт кто-то другой. Под блокировкой занятость пересчитывается отдельным запросом —
    снимок первого запроса мог быть сделан до чужого commit и не видеть свежую выдачу.
    """
    touched_by_me = exists().where(Assignment.work_id == Work.id, Assignment.member_id == member_id)
    skipped: list[uuid.UUID] = []
    for _ in range(_MAX_CLAIM_ATTEMPTS):
        query = _available_works(campaign, member_id, cutoff)
        if skipped:
            query = query.where(Work.id.not_in(skipped))
        # Сначала работы, к которым участник ещё не прикасался (не отпускал), затем по порядку.
        query = (
            query.order_by(touched_by_me, Work.created_at, Work.id)
            .limit(1)
            .with_for_update(of=Work, skip_locked=True)
        )
        work = (await session.execute(query)).scalar_one_or_none()
        if work is None:
            return None
        if await _count_live(session, work.id, cutoff) < campaign.n_reviews_per_work:
            return work
        skipped.append(work.id)
    return None


async def claim_next_own(
    session: AsyncSession, *, member_id: uuid.UUID, cutoff: datetime
) -> Assignment | None:
    """p2p: следующая из заранее назначенных участнику выдач (не сделанная, не «живая»)."""
    query = (
        _open_own_assignments(select(Assignment), member_id, cutoff)
        # Отпущенные выдачи обновлялись позже остальных — уходят в конец.
        .order_by(Assignment.updated_at, Assignment.created_at, Assignment.id)
        .limit(1)
        .with_for_update(of=Assignment, skip_locked=True)
    )
    return (await session.execute(query)).scalar_one_or_none()


def _open_own_assignments(query: Select, member_id: uuid.UUID, cutoff: datetime) -> Select:
    """Назначенные участнику выдачи, которые ещё предстоит сделать.

    Собственная работа исключается и здесь — независимо от того, как выдачи были созданы.
    """
    return query.join(Work, Work.id == Assignment.work_id).where(
        Assignment.member_id == member_id,
        ~_is_live(cutoff),
        or_(Work.author_member_id.is_(None), Work.author_member_id != member_id),
    )


async def add_assignments(
    session: AsyncSession,
    *,
    campaign_id: uuid.UUID,
    pairs: Iterable[tuple[uuid.UUID, uuid.UUID]],
) -> int:
    """Создать выдачи `pending` для пар (работа, участник). Возвращает их число."""
    assignments = [
        Assignment(campaign_id=campaign_id, work_id=work_id, member_id=member_id)
        for work_id, member_id in pairs
    ]
    session.add_all(assignments)
    await session.flush()
    return len(assignments)


async def count_available_works(
    session: AsyncSession, *, campaign: Campaign, member_id: uuid.UUID, cutoff: datetime
) -> int:
    subquery = _available_works(campaign, member_id, cutoff).subquery()
    return (await session.execute(select(func.count()).select_from(subquery))).scalar_one()


async def count_available_own(
    session: AsyncSession, *, member_id: uuid.UUID, cutoff: datetime
) -> int:
    query = _open_own_assignments(select(func.count()).select_from(Assignment), member_id, cutoff)
    return (await session.execute(query)).scalar_one()


async def get_active(
    session: AsyncSession, member_id: uuid.UUID, cutoff: datetime
) -> Assignment | None:
    """Выдача, которую участник сейчас держит (lock ещё не истёк)."""
    query = (
        select(Assignment)
        .where(
            Assignment.member_id == member_id,
            Assignment.status == AssignmentStatus.IN_PROGRESS,
            Assignment.locked_at > cutoff,
        )
        .order_by(Assignment.locked_at)
        .limit(1)
    )
    return (await session.execute(query)).scalar_one_or_none()


async def get_for_pair(
    session: AsyncSession, *, work_id: uuid.UUID, member_id: uuid.UUID
) -> Assignment | None:
    query = select(Assignment).where(
        Assignment.work_id == work_id, Assignment.member_id == member_id
    )
    return (await session.execute(query)).scalar_one_or_none()


async def get_assignment(
    session: AsyncSession, assignment_id: uuid.UUID, *, for_update: bool = False
) -> Assignment | None:
    if not for_update:
        return await session.get(Assignment, assignment_id)
    return await session.get(
        Assignment, assignment_id, with_for_update=True, populate_existing=True
    )


async def add_assignment(
    session: AsyncSession, *, campaign_id: uuid.UUID, work_id: uuid.UUID, member_id: uuid.UUID
) -> Assignment:
    assignment = Assignment(campaign_id=campaign_id, work_id=work_id, member_id=member_id)
    session.add(assignment)
    await session.flush()
    return assignment


async def reviewer_has_assignment(
    session: AsyncSession, *, work_id: uuid.UUID, reviewer_id: uuid.UUID
) -> bool:
    """Есть ли у пользователя выдача по работе, взятая в работу или сделанная."""
    query = (
        select(Assignment.id)
        .join(CampaignMember, CampaignMember.id == Assignment.member_id)
        .where(
            Assignment.work_id == work_id,
            CampaignMember.reviewer_id == reviewer_id,
            Assignment.status.in_([AssignmentStatus.IN_PROGRESS, AssignmentStatus.DONE]),
        )
        .limit(1)
    )
    return (await session.execute(query)).first() is not None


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
