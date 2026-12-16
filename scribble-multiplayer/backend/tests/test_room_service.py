import pytest

from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError

import app.services.room_service as room_service

from app.models.room import Room
from app.models.room_membership import RoomMembership

from app.repositories.membership_repository import create_membership

@pytest.mark.asyncio
async def test_create_room_with_host(db_session):
    room = await room_service.create_room_with_host(
        session=db_session,
        room_code="HOST001",
        host_display_name="Host Player",
        session_token_hash="host_hash_01",
    )

    assert room.id is not None
    assert room.host_membership_id is not None
    assert room.status == "waiting"

    membership = await db_session.scalar(
        select(RoomMembership).where(
            RoomMembership.id == room.host_membership_id
        )
    )

    assert membership is not None
    assert membership.room_id == room.id
    assert membership.display_name == "Host Player"

@pytest.mark.asyncio
async def test_transaction_roolback(db_session, monkeypatch):
    async def create_invalid_membership(session, membership):
        membership.status = "invalide_status"

        return await create_membership(session, membership)

    monkeypatch.setattr(
        room_service,
        "create_membership",
        create_invalid_membership,
    )

    with pytest.raises(ValueError):
        await room_service.create_room_with_host(
            session=db_session,
            room_code="ROLL001",
            host_display_name="Rollback Test",
            session_token_hash="roolback_hash"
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
async def test_duplicate_room_code(db_session):
    await room_service.create_room_with_host(
        session=db_session,
        room_code="DUP001",
        host_display_name="First Host",
        session_token_hash="first_hash",
    )

    with pytest.raises(ValueError):
        await room_service.create_room_with_host(
            session=db_session,
            room_code="DUP001",
            host_display_name="Second Host",
            session_token_hash="second_hash",
        )

    room_count = await db_session.scalar(
        select(func.count()).select_from(Room)
    )

    membership_count = await db_session.scalar(
        select(func.count()).select_from(RoomMembership)
    )

    assert room_count == 1
    assert membership_count == 1