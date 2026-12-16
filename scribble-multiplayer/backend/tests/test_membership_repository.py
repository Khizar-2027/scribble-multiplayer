import pytest

from app.models.room import Room
from app.models.room_membership import RoomMembership

from app.repositories.room_repository import create_room

from app.repositories.membership_repository import(
    create_membership,
    get_memberships_by_room_id,
    update_membership_status
)

@pytest.mark.asyncio
async def test_create_membership(db_session):
    room = Room(code="MEM001")
    await create_room(db_session, room)

    membership = RoomMembership(
        room_id=room.id,
        display_name="Test Player",
        session_token_hash="test_hash_001",
        status="connected",
    )

    result = await create_membership(db_session, membership)
    await db_session.commit()

    assert result.id is not None
    assert result.room_id == room.id
    assert result.display_name == "Test Player"


@pytest.mark.asyncio
async def test_get_membership_by_room_id(db_session):
    room = Room(code="MEM002")
    await create_room(db_session, room)

    membership = RoomMembership(
        room_id=room.id,
        display_name="Player One",
        session_token_hash="test_hash_002",
    )

    await create_membership(db_session, membership)
    await db_session.commit()

    result = await get_memberships_by_room_id(
        db_session,
        room.id
    )

    assert len(result) == 1
    assert result[0].display_name == "Player One"


@pytest.mark.asyncio
async def test_update_membership_status(db_session):
    room = Room(code="MEM003")
    await create_room(db_session, room)

    membership = RoomMembership(
        room_id=room.id,
        display_name="Player Two",
        session_token_hash="test_hash_003",
    )

    await create_membership(db_session, membership)

    result = await update_membership_status(
        db_session,
        membership,
        "disconnected",
    )

    await db_session.commit()

    assert result.status == "disconnected"

    