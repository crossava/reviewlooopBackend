import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import WorkKind
from app.models import Work


async def get_work(session: AsyncSession, work_id: uuid.UUID) -> Work | None:
    return await session.get(Work, work_id)


async def lock_work(session: AsyncSession, work_id: uuid.UUID) -> None:
    """Занять строку работы до конца транзакции — тот же замок, что берёт выдача из очереди."""
    await session.execute(select(Work.id).where(Work.id == work_id).with_for_update())


async def list_works(session: AsyncSession, campaign_id: uuid.UUID) -> Sequence[Work]:
    query = select(Work).where(Work.campaign_id == campaign_id).order_by(Work.created_at, Work.id)
    return (await session.execute(query)).scalars().all()


async def list_work_authors(
    session: AsyncSession, campaign_id: uuid.UUID
) -> list[tuple[uuid.UUID, uuid.UUID | None]]:
    """Пары (работа, автор-участник) в порядке добавления."""
    query = (
        select(Work.id, Work.author_member_id)
        .where(Work.campaign_id == campaign_id)
        .order_by(Work.created_at, Work.id)
    )
    return [(work_id, author_id) for work_id, author_id in (await session.execute(query)).all()]


async def count_works(session: AsyncSession, campaign_id: uuid.UUID) -> int:
    query = select(func.count()).select_from(Work).where(Work.campaign_id == campaign_id)
    return (await session.execute(query)).scalar_one()


async def count_works_without_author(session: AsyncSession, campaign_id: uuid.UUID) -> int:
    query = (
        select(func.count())
        .select_from(Work)
        .where(Work.campaign_id == campaign_id, Work.author_member_id.is_(None))
    )
    return (await session.execute(query)).scalar_one()


async def list_file_paths(session: AsyncSession, campaign_id: uuid.UUID) -> Sequence[str]:
    query = select(Work.file_path).where(
        Work.campaign_id == campaign_id, Work.file_path.is_not(None)
    )
    return [path for path in (await session.execute(query)).scalars() if path]


async def is_author(session: AsyncSession, member_id: uuid.UUID) -> bool:
    query = select(Work.id).where(Work.author_member_id == member_id).limit(1)
    return (await session.execute(query)).first() is not None


async def add_work(
    session: AsyncSession,
    *,
    campaign_id: uuid.UUID,
    title: str,
    kind: WorkKind,
    url: str | None = None,
    file_path: str | None = None,
    file_name: str | None = None,
    author_name: str | None = None,
    author_member_id: uuid.UUID | None = None,
) -> Work:
    work = Work(
        campaign_id=campaign_id,
        title=title,
        kind=kind,
        url=url,
        file_path=file_path,
        file_name=file_name,
        author_name=author_name,
        author_member_id=author_member_id,
    )
    session.add(work)
    await session.flush()
    return work


async def delete_work(session: AsyncSession, work: Work) -> None:
    await session.delete(work)
    await session.flush()
