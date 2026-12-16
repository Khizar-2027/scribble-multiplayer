import pytest_asyncio

from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker,
    AsyncSession,
)

from sqlalchemy.engine import make_url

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
        for table_name in [
            "guesses",
            "score_events",
            "turns",
            "game_players",
            "games",
            "rooms",
            "room_memberships",
        ]:
            await connection.exec_driver_sql(
                "TRUNCATE TABLE rooms CASCADE"
            )
    