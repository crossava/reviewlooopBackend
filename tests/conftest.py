import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.api.deps import get_file_storage, get_session
from app.core.config import get_settings
from app.integrations.file_storage import LocalFileStorage
from app.main import create_app
from app.models import Base

BACKEND_ROOT = Path(__file__).resolve().parent.parent
TEST_DATABASE_URL = get_settings().test_database_url


async def _recreate_test_database() -> None:
    url = make_url(TEST_DATABASE_URL)
    database = url.database or ""
    if not database.endswith("_test"):
        raise RuntimeError(
            f"Отказ: имя тестовой БД должно оканчиваться на _test, а не {database!r}"
        )

    server = {"host": url.host, "port": url.port, "user": url.username, "password": url.password}
    admin = await asyncpg.connect(database="postgres", **server)
    try:
        exists = await admin.fetchval("select 1 from pg_database where datname = $1", database)
        if not exists:
            await admin.execute(f'create database "{database}"')
    finally:
        await admin.close()

    test_db = await asyncpg.connect(database=database, **server)
    try:
        await test_db.execute("drop schema if exists public cascade")
        await test_db.execute("create schema public")
    finally:
        await test_db.close()


@pytest.fixture(scope="session")
def _test_database() -> Iterator[None]:
    """Чистая тестовая БД со схемой, накатанной миграциями (заодно проверяет их)."""
    asyncio.run(_recreate_test_database())

    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    config.attributes["configure_logger"] = False
    previous = os.environ.get("ALEMBIC_DATABASE_URL")
    os.environ["ALEMBIC_DATABASE_URL"] = TEST_DATABASE_URL
    try:
        command.upgrade(config, "head")
    finally:
        if previous is None:
            os.environ.pop("ALEMBIC_DATABASE_URL", None)
        else:
            os.environ["ALEMBIC_DATABASE_URL"] = previous
    yield


@pytest.fixture(scope="session")
async def engine(_test_database: None) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(TEST_DATABASE_URL)
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Сессия во внешней транзакции: commit() в сервисах работает, после теста всё откатывается."""
    async with engine.connect() as connection:
        transaction = await connection.begin()
        session = AsyncSession(
            bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()


@pytest.fixture
async def session_factory(engine: AsyncEngine) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Настоящие независимые соединения — для тестов блокировок и гонок.

    Данные коммитятся по-настоящему, поэтому после теста все таблицы очищаются.
    """
    yield async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    async with engine.begin() as connection:
        await connection.execute(text(f"truncate {tables} cascade"))


TEST_MAX_UPLOAD_BYTES = 4096


@pytest.fixture
def upload_dir(tmp_path: Path) -> Path:
    return tmp_path / "uploads"


@pytest.fixture
async def client(db_session: AsyncSession, upload_dir: Path) -> AsyncIterator[AsyncClient]:
    app = create_app()

    async def _override_get_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_session] = _override_get_session
    app.dependency_overrides[get_file_storage] = lambda: LocalFileStorage(
        upload_dir, max_bytes=TEST_MAX_UPLOAD_BYTES
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


async def login_organizer(client: AsyncClient, name: str) -> dict[str, str]:
    response = await client.post(
        "/api/auth/organizer",
        json={"secret": get_settings().organizer_secret, "name": name},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
async def organizer_headers(client: AsyncClient) -> dict[str, str]:
    return await login_organizer(client, "Организатор")


@pytest.fixture
async def other_organizer_headers(client: AsyncClient) -> dict[str, str]:
    return await login_organizer(client, "Другой организатор")
