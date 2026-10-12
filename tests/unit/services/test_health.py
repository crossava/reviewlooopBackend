from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.services.health import check_database


async def test_check_database_false_when_db_unreachable() -> None:
    engine = create_async_engine("postgresql+asyncpg://nobody:nobody@127.0.0.1:1/nothing")
    try:
        async with AsyncSession(engine) as session:
            assert await check_database(session) is False
    finally:
        await engine.dispose()
