
import pytest

from sqlalchemy import select, func

import app.services.room_service as room_service

from app.models.room import Room
from app.models.room_membership import RoomMembership

from app.repositories.membership_repository import create_membership

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession
from app.services.room_service import create_room_with_host, join_room

from sqlalchemy.exc import IntegrityError

import app.services.room_service as room_service

from app.services.room_service import create_room_with_host
from app.repositories.room_repository import get_room_by_code
from app.repositories.membership_repository import get_memberships_by_room_id

from app.core.exceptions import (
    RoomNotFoundError,
    RoomFullError,
    RoomClosedError,
)

@pytest.mark.asyncio
async def test_create_room_with_host(db_session, monkeypatch):
    monkeypatch.setattr(
        room_service,
        "generate_room_code",
        lambda: "HOST01",
    )

    room, raw_token = await room_service.create_room_with_host(
        session=db_session,
        host_display_name="Host Player",
        max_players=8,
    )

    assert room.id is not None
    assert room.host_membership_id is not None
    assert room.status == "waiting"
    assert room.code == "HOST01"

    membership = await db_session.scalar(
        select(RoomMembership).where(
            RoomMembership.id == room.host_membership_id
        )
    )

    assert membership is not None
    assert membership.room_id == room.id
    assert membership.display_name == "Host Player"

    # Verify the raw token is not stored in the database.
    assert membership.session_token_hash != raw_token
    assert membership.session_token_hash == room_service.hash_session_token(
        raw_token
    )


@pytest.mark.asyncio
async def test_transaction_rollback(db_session, monkeypatch):
    async def create_invalid_membership(session, membership):
        membership.status = "invalid_status"
        return await create_membership(session, membership)

    monkeypatch.setattr(
        room_service,
        "create_membership",
        create_invalid_membership,
    )

    with pytest.raises(IntegrityError):
        await room_service.create_room_with_host(
            session=db_session,
            host_display_name="Rollback Test",
        )

    room_count = await db_session.scalar(
        select(func.count()).select_from(Room)
    )

    membership_count = await db_session.scalar(
        select(func.count()).select_from(RoomMembership)
    )

    assert room_count == 0
    assert membership_count == 0


@pytest.mark.asyncio
async def test_duplicate_room_code_is_retried(db_session, monkeypatch):
    # First room gets DUP001.
    monkeypatch.setattr(
        room_service,
        "generate_room_code",
        lambda: "DUP001",
    )

    first_room, _ = await room_service.create_room_with_host(
        session=db_session,
        host_display_name="First Host",
    )

    assert first_room.code == "DUP001"

    # Second attempt first generates the existing code,
    # then generates a new code.
    codes = iter(["DUP001", "NEW002"])

    monkeypatch.setattr(
        room_service,
        "generate_room_code",
        lambda: next(codes),
    )

    second_room, _ = await room_service.create_room_with_host(
        session=db_session,
        host_display_name="Second Host",
    )

    assert second_room.code == "NEW002"
    assert second_room.code != first_room.code

    room_count = await db_session.scalar(
        select(func.count()).select_from(Room)
    )

    membership_count = await db_session.scalar(
        select(func.count()).select_from(RoomMembership)
    )

    assert room_count == 2
    assert membership_count == 2


@pytest.mark.asyncio
async def test_join_room_successfully(db_session):
    # Create a room with its host.
    room, _ = await room_service.create_room_with_host(
        session=db_session,
        host_display_name="Host Player",
        max_players=4,
    )

    # Join the room.
    joined_room, membership, raw_token = await room_service.join_room(
        session=db_session,
        room_code=room.code,
        display_name="Joining Player",
    )

    assert joined_room.id == room.id
    assert membership.room_id == room.id
    assert membership.display_name == "Joining Player"
    assert membership.status == "connected"

    # Verify that the raw token is not stored.
    assert membership.session_token_hash != raw_token
    assert membership.session_token_hash == room_service.hash_session_token(
        raw_token
    )


@pytest.mark.asyncio
async def test_join_nonexistent_room(db_session):
    with pytest.raises(RoomNotFoundError, match="Room not found"):
        await room_service.join_room(
            session=db_session,
            room_code="NOTFND",
            display_name="New Player",
        )


@pytest.mark.asyncio
async def test_join_full_room(db_session):
    # Capacity is 2: host + one additional player.
    room, _ = await room_service.create_room_with_host(
        session=db_session,
        host_display_name="Host Player",
        max_players=2,
    )

    await room_service.join_room(
        session=db_session,
        room_code=room.code,
        display_name="Second Player",
    )

    # A third player must not be allowed.
    with pytest.raises(RoomFullError, match="Room is full."):
        await room_service.join_room(
            session=db_session,
            room_code=room.code,
            display_name="Third Player",
        )


@pytest.mark.asyncio
async def test_join_closed_room(db_session):
    room, _ = await room_service.create_room_with_host(
        session=db_session,
        host_display_name="Host Player",
    )

    # Change the room status and commit it.
    room.status = "closed"
    await db_session.commit()

    with pytest.raises(RoomClosedError, match="not accepting players"):
        await room_service.join_room(
            session=db_session,
            room_code=room.code,
            display_name="New Player",
        )


@pytest.mark.asyncio
async def test_get_room_details(db_session):
    room, _ = await room_service.create_room_with_host(
        session=db_session,
        host_display_name="Host Player",
        max_players=4,
    )

    await room_service.join_room(
        session=db_session,
        room_code=room.code,
        display_name="Second Player",
    )

    details = await room_service.get_room_details(
        session=db_session,
        room_code=room.code,
    )

    assert details.room_code == room.code
    assert details.status == "waiting"
    assert details.max_players == 4
    assert details.player_count == 2
    assert len(details.players) == 2

    host = next(player for player in details.players if player.is_host)

    assert host.display_name == "Host Player"

    assert all(
        not hasattr(player, "session_token_hash")
        for player in details.players
    )


@pytest.mark.asyncio
async def test_get_details_for_nonexistent_room(db_session):
    with pytest.raises(RoomNotFoundError, match="Room not found"):
        await room_service.get_room_details(
            session=db_session,
            room_code="NOTFND",
        )

@pytest.mark.asyncio
async def test_concurrent_joins_respect_room_capacity(test_engine):

    TestSessionLocal = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    # Step 1: Create a room with capacity for 2 players.
    async with TestSessionLocal() as session:
        room, host_token = await create_room_with_host(
            session=session,
            host_display_name="Host",
            max_players=2,
        )

        room_code = room.code

    # Step 2: Define two independent join attempts.
    async def attempt_join(display_name: str):
        async with TestSessionLocal() as session:
            try:
                return await join_room(
                    session=session,
                    room_code=room_code,
                    display_name=display_name,
                )
            except Exception as error:
                return error

    # Step 3: Run both attempts simultaneously.
    results = await asyncio.gather(
        attempt_join("Player1"),
        attempt_join("Player2"),
    )

    # Step 4: Exactly one player should join successfully.
    successful_joins = [
        result for result in results
        if isinstance(result, tuple)
    ]

    
    failed_joins = [
        result for result in results
        if isinstance(result, RoomFullError)
    ]

    assert len(successful_joins) == 1
    assert len(failed_joins) == 1
    assert str(failed_joins[0]) == "Room is full."

    # Step 5: Verify the final database state.
    async with TestSessionLocal() as session:
        statement = select(RoomMembership).where(
            RoomMembership.room_id == room.id,
            RoomMembership.status != "left",
        )

        result = await session.execute(statement)
        memberships = result.scalars().all()

        assert len(memberships) == 2

async def test_actual_room_code_collision_is_retried(
    db_session,
    monkeypatch,
):
    # Arrange: force the first room to use DUP001.
    monkeypatch.setattr(
        room_service,
        "generate_room_code",
        lambda: "DUP001",
    )

    first_room, _ = await room_service.create_room_with_host(
        db_session,
        host_display_name="First Host",
    )

    assert first_room.code == "DUP001"

    # Force the second creation to collide, then retry with NEW002.
    codes = iter(["DUP001", "NEW002"])

    async def fake_generate_unique_room_code(session):
        return next(codes)

    monkeypatch.setattr(
        room_service,
        "generate_unique_room_code",
        fake_generate_unique_room_code,
    )

    # Act.
    second_room, raw_token = await room_service.create_room_with_host(
        db_session,
        host_display_name="Second Host",
    )

    # Assert.
    assert second_room.code == "NEW002"
    assert raw_token is not None

    memberships = await get_memberships_by_room_id(
        db_session,
        second_room.id,
    )

    assert len(memberships) == 1
    assert memberships[0].display_name == "Second Host"