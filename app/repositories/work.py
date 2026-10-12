import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Work


async def count_works(session: AsyncSession, campaign_id: uuid.UUID) -> int:
    query = select(func.count()).select_from(Work).where(Work.campaign_id == campaign_id)
    return (await session.execute(query)).scalar_one()
