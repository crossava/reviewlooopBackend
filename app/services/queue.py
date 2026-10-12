"""Очередь проверки: выдача следующей работы, удержание (lock) и возврат."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import Conflict, NotFound, QueueEmpty
from app.domain.enums import AssignmentStatus, CampaignMode, CampaignStatus
from app.dto.queue import ClaimedAssignment, QueueState
from app.models import Assignment, Campaign, Reviewer
from app.repositories import assignment as assignment_repo
from app.repositories import reviewer as reviewer_repo
from app.repositories import work as work_repo
from app.services import reviewer as reviewer_service


def lock_timeout(campaign: Campaign) -> timedelta:
    return timedelta(minutes=campaign.lock_timeout_minutes)


def is_lock_alive(assignment: Assignment, campaign: Campaign, now: datetime) -> bool:
    return assignment.locked_at is not None and assignment.locked_at > now - lock_timeout(campaign)


async def _claimed(
    session: AsyncSession, assignment: Assignment, campaign: Campaign
) -> ClaimedAssignment:
    work = await work_repo.get_work(session, assignment.work_id)
    if work is None:  # работа удалена каскадом вместе с выдачей — сюда не дойти
        raise NotFound("Работа не найдена")
    expires_at = assignment.locked_at + lock_timeout(campaign) if assignment.locked_at else None
    return ClaimedAssignment(assignment=assignment, work=work, lock_expires_at=expires_at)


async def claim_next(
    session: AsyncSession, reviewer: Reviewer, campaign_id: uuid.UUID
) -> ClaimedAssignment:
    """Взять следующую непроверенную работу. Пока lock жив, возвращает уже взятую.

    Порядок блокировок: участник → работа → выдача (тот же порядок у фидбека: работа → выдача).
    """
    member, campaign = await reviewer_service.get_membership(
        session, reviewer, campaign_id, for_update=True
    )
    if campaign.status is not CampaignStatus.ACTIVE:
        raise Conflict("Кампания не запущена или уже завершена")

    now = datetime.now(UTC)
    cutoff = now - lock_timeout(campaign)

    current = await assignment_repo.get_active(session, member.id, cutoff)
    if current is not None:
        return await _claimed(session, current, campaign)

    if campaign.mode is CampaignMode.P2P:
        assignment = await assignment_repo.claim_next_own(
            session, member_id=member.id, cutoff=cutoff
        )
        if assignment is None:
            raise QueueEmpty("Очередь пуста")
    else:
        work = await assignment_repo.claim_next_work(
            session, campaign=campaign, member_id=member.id, cutoff=cutoff
        )
        if work is None:
            raise QueueEmpty("Очередь пуста")
        # Своя старая выдача (отпущенная или протухшая) переиспользуется: пара уникальна.
        assignment = await assignment_repo.get_for_pair(
            session, work_id=work.id, member_id=member.id
        ) or await assignment_repo.add_assignment(
            session, campaign_id=campaign.id, work_id=work.id, member_id=member.id
        )

    assignment.status = AssignmentStatus.IN_PROGRESS
    assignment.locked_at = now
    await session.commit()
    return await _claimed(session, assignment, campaign)


async def get_own_assignment(
    session: AsyncSession, reviewer: Reviewer, assignment_id: uuid.UUID, *, for_update: bool = False
) -> Assignment:
    """Выдача текущего пользователя; чужая и несуществующая — NotFound.

    Принадлежность проверяется до блокировки: чужую выдачу посторонний занять не может.
    """
    assignment = await assignment_repo.get_assignment(session, assignment_id)
    member = assignment and await reviewer_repo.get_member(session, assignment.member_id)
    if assignment is None or member is None or member.reviewer_id != reviewer.id:
        raise NotFound("Выдача не найдена")
    if for_update:
        assignment = await assignment_repo.get_assignment(session, assignment_id, for_update=True)
        if assignment is None:
            raise NotFound("Выдача не найдена")
    return assignment


async def release(session: AsyncSession, reviewer: Reviewer, assignment_id: uuid.UUID) -> None:
    """Вернуть взятую работу в очередь без фидбека."""
    assignment = await get_own_assignment(session, reviewer, assignment_id, for_update=True)
    if assignment.status is not AssignmentStatus.IN_PROGRESS:
        raise Conflict("Вернуть в очередь можно только взятую в работу выдачу")
    assignment.status = AssignmentStatus.PENDING
    assignment.locked_at = None
    await session.commit()


async def get_state(
    session: AsyncSession, reviewer: Reviewer, campaign_id: uuid.UUID
) -> QueueState:
    member, campaign = await reviewer_service.get_membership(session, reviewer, campaign_id)
    cutoff = datetime.now(UTC) - lock_timeout(campaign)

    current = await assignment_repo.get_active(session, member.id, cutoff)
    done = await assignment_repo.count_done_by_member(session, [member.id])
    if campaign.mode is CampaignMode.P2P:
        available = await assignment_repo.count_available_own(
            session, member_id=member.id, cutoff=cutoff
        )
    else:
        available = await assignment_repo.count_available_works(
            session, campaign=campaign, member_id=member.id, cutoff=cutoff
        )
    return QueueState(
        campaign=campaign,
        member=member,
        current=await _claimed(session, current, campaign) if current else None,
        done_count=done.get(member.id, 0),
        available_count=available,
    )
