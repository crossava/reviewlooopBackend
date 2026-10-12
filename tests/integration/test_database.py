from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def test_session_executes_query(db_session: AsyncSession) -> None:
    result = await db_session.execute(text("select 1"))

    assert result.scalar_one() == 1


async def test_session_uses_test_database(db_session: AsyncSession) -> None:
    result = await db_session.execute(text("select current_database()"))

    assert result.scalar_one() == "reviewloop_test"
