from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.domain.enums import CampaignMode, CampaignStatus, FeedbackKind, Role
from app.models import Base, Campaign, Criterion, Feedback, Reviewer
from tests.integration.models.factories import make_graph


async def test_full_graph_persists(db_session: AsyncSession) -> None:
    graph = await make_graph(db_session)
    await db_session.commit()
    db_session.expunge_all()

    feedback = (
        await db_session.execute(select(Feedback).where(Feedback.id == graph.feedback.id))
    ).scalar_one()

    assert feedback.kind is FeedbackKind.TEXT
    assert feedback.text == "Хорошо"
    assert [score.value for score in feedback.scores] == [4]


async def test_migration_matches_models(engine: AsyncEngine) -> None:
    def _diff(connection: Connection) -> list:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        return compare_metadata(context, Base.metadata)

    async with engine.connect() as connection:
        diff = await connection.run_sync(_diff)

    assert diff == []


async def test_campaign_defaults(db_session: AsyncSession) -> None:
    owner = Reviewer(display_name="Организатор", role=Role.ORGANIZER)
    db_session.add(owner)
    await db_session.flush()
    campaign = Campaign(owner_id=owner.id, title="Проверка", mode=CampaignMode.EXPERT)
    db_session.add(campaign)
    await db_session.flush()

    assert campaign.status is CampaignStatus.DRAFT
    assert (campaign.scale_min, campaign.scale_max) == (1, 5)
    assert campaign.n_reviews_per_work == 1
    assert campaign.lock_timeout_minutes == 30
    assert campaign.started_at is None


async def test_campaign_criteria_ordered_by_position(db_session: AsyncSession) -> None:
    owner = Reviewer(display_name="Организатор", role=Role.ORGANIZER)
    db_session.add(owner)
    await db_session.flush()
    campaign = Campaign(owner_id=owner.id, title="Проверка", mode=CampaignMode.EXPERT)
    db_session.add(campaign)
    await db_session.flush()
    db_session.add_all(
        [
            Criterion(campaign_id=campaign.id, title="третий", position=2),
            Criterion(campaign_id=campaign.id, title="первый", position=0),
            Criterion(campaign_id=campaign.id, title="второй", position=1),
        ]
    )
    await db_session.commit()
    db_session.expunge_all()

    loaded = (
        await db_session.execute(select(Campaign).where(Campaign.id == campaign.id))
    ).scalar_one()

    assert [criterion.title for criterion in loaded.criteria] == ["первый", "второй", "третий"]
