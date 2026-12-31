
import pytest
import pytest_asyncio

from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker,
    AsyncSession,
)

from app.main import app as fastapi_app
from app.api.deps import get_db
from app.core.config import get_settings
from app.db.base import Base

import app.models


@pytest_asyncio.fixture
async def test_engine():
    settings = get_settings()

    database_url = make_url(settings.DATABASE_URL).set(
        database="scribble_test_db"
    )

    engine = create_async_engine(
        database_url,
        pool_pre_ping=True,
    )

    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        yield engine

    finally:
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.drop_all)
        finally:
            await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine):
    TestSessionLocal = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with TestSessionLocal() as session:
        try:
            yield session
        finally:
            await session.rollback()


@pytest_asyncio.fixture(autouse=True)
async def clean_test_data(test_engine):
    yield

    async with test_engine.begin() as connection:
        await connection.exec_driver_sql(
            "TRUNCATE TABLE rooms CASCADE"
        )


@pytest.fixture
def test_session_factory(test_engine):
    return async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


@pytest.fixture
def api_client(test_session_factory):
    async def override_get_db():
        async with test_session_factory() as session:
            yield session

    fastapi_app.dependency_overrides[get_db] = override_get_db

    yield AsyncClient(
        transport=ASGITransport(app=fastapi_app),
        base_url="http://test",
    )

    fastapi_app.dependency_overrides.clear()
