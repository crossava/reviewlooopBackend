import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import CampaignMode, FeedbackKind, Role, WorkKind
from app.models import (
    Assignment,
    Base,
    Campaign,
    CampaignMember,
    Criterion,
    Feedback,
    FeedbackScore,
    Work,
)
from tests.integration.models.factories import make_graph


async def _flush_expecting_integrity_error(session: AsyncSession, obj: Base) -> None:
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            session.add(obj)
            await session.flush()


async def test_invite_token_is_unique(db_session: AsyncSession) -> None:
    graph = await make_graph(db_session)

    duplicate = CampaignMember(
        campaign_id=graph.campaign.id,
        role=Role.STUDENT,
        display_name="Вера",
        invite_token=graph.member.invite_token,
    )

    await _flush_expecting_integrity_error(db_session, duplicate)


async def test_member_cannot_get_same_work_twice(db_session: AsyncSession) -> None:
    graph = await make_graph(db_session)

    duplicate = Assignment(
        campaign_id=graph.campaign.id, work_id=graph.work.id, member_id=graph.member.id
    )

    await _flush_expecting_integrity_error(db_session, duplicate)


async def test_one_feedback_per_assignment(db_session: AsyncSession) -> None:
    graph = await make_graph(db_session)

    second = Feedback(assignment_id=graph.assignment.id, kind=FeedbackKind.TEXT, text="Ещё раз")

    await _flush_expecting_integrity_error(db_session, second)


async def test_score_unique_per_criterion(db_session: AsyncSession) -> None:
    graph = await make_graph(db_session)

    duplicate = FeedbackScore(
        feedback_id=graph.feedback.id, criterion_id=graph.criterion.id, value=2
    )

    await _flush_expecting_integrity_error(db_session, duplicate)


async def test_work_requires_url_or_file(db_session: AsyncSession) -> None:
    graph = await make_graph(db_session)

    empty = Work(campaign_id=graph.campaign.id, title="Пусто", kind=WorkKind.URL)

    await _flush_expecting_integrity_error(db_session, empty)


async def test_feedback_requires_text_or_audio(db_session: AsyncSession) -> None:
    graph = await make_graph(db_session)
    other = Assignment(
        campaign_id=graph.campaign.id, work_id=graph.work.id, member_id=graph.author.id
    )
    db_session.add(other)
    await db_session.flush()

    empty = Feedback(assignment_id=other.id, kind=FeedbackKind.VOICE)

    await _flush_expecting_integrity_error(db_session, empty)


async def test_scale_min_must_be_below_max(db_session: AsyncSession) -> None:
    graph = await make_graph(db_session)

    bad = Campaign(
        owner_id=graph.organizer.id,
        title="Шкала",
        mode=CampaignMode.EXPERT,
        scale_min=5,
        scale_max=5,
    )

    await _flush_expecting_integrity_error(db_session, bad)


async def test_n_reviews_per_work_must_be_positive(db_session: AsyncSession) -> None:
    graph = await make_graph(db_session)

    bad = Campaign(
        owner_id=graph.organizer.id, title="N", mode=CampaignMode.P2P, n_reviews_per_work=0
    )

    await _flush_expecting_integrity_error(db_session, bad)


async def test_deleting_campaign_cascades(db_session: AsyncSession) -> None:
    graph = await make_graph(db_session)
    await db_session.commit()

    await db_session.delete(graph.campaign)
    await db_session.commit()

    for model in (Work, Assignment, Feedback, FeedbackScore, Criterion, CampaignMember):
        count = (await db_session.execute(select(func.count()).select_from(model))).scalar_one()
        assert count == 0, model.__tablename__


async def test_updated_at_readable_after_orm_update(db_session: AsyncSession) -> None:
    graph = await make_graph(db_session)
    await db_session.commit()

    graph.campaign.title = "Новое название"
    await db_session.commit()

    assert graph.campaign.updated_at >= graph.campaign.created_at
