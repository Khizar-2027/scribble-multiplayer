import uuid 

import pytest

from app.models.room import Room
from app.repositories.room_repository import(
    create_room,
    get_room_by_id,
    get_room_by_code,
    update_room_status,
    delete_room,
)

@pytest.mark.asyncio
async def test_create_room(db_session):
    room = Room(code="TEST001")

    result = await create_room(db_session, room)
    await db_session.commit()

    assert result.id is not None
    assert result.code == "TEST001"
    assert result.status == "waiting"

@pytest.mark.asyncio
async def test_get_room_by_id(db_session):
    room = Room(code="TEST002")
    await create_room(db_session, room)
    await db_session.commit()

    result = await get_room_by_id(db_session, room.id)

    assert result is not None
    assert result.id == room.id

@pytest.mark.asyncio
async def test_get_room_by_code(db_session):
        room = Room(code="TEST003")
        await create_room(db_session, room)
        await db_session.commit()
    
        result = await get_room_by_code(db_session, "TEST003") 

        assert result is not None
        assert result.code == "TEST003"


@pytest.mark.asyncio
async def test_get_nonexistent_room(db_session):
     result = await get_room_by_id(db_session, uuid.uuid4())

     assert result is None



@pytest.mark.asyncio
async def test_update_room_status(db_session):
     room = Room(code="TEST004")
     await create_room(db_session, room)

     result = await update_room_status(
          db_session,
          room,
          "in_game",
     )
     await db_session.commit()

     assert result.status == "in_game"

@pytest.mark.asyncio
async def test_delete_room(db_session):
     room = Room(code="TEST005")
     await create_room(db_session, room)
     await db_session.commit()

     await delete_room(db_session, room)
     await db_session.commit()

     result = await get_room_by_id(db_session, room.id)

     assert result is None