import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.room import Room


async def get_room_by_id(
    session: AsyncSession,
    room_id: uuid.UUID,
) -> Room | None:
    statement = select(Room).where(Room.id == room_id)
    result = await session.execute(statement)
    return result.scalar_one_or_none()


async def get_room_by_code(
    session: AsyncSession,
    room_code: str,
) -> Room | None:
    statement = select(Room).where(Room.code == room_code)
    result = await session.execute(statement)
    return result.scalar_one_or_none()

async def create_room(
        session: AsyncSession,
        room: Room,
) -> Room:
    session.add(room)
    await session.flush()
    return room

async def update_room_status(
        session: AsyncSession,
        room: Room,
        new_status: str,
) -> Room:
    room.status = new_status
    await session.flush()
    return room

async def delete_room(
        session: AsyncSession,
        room: Room,
) -> None:
    await session.delete(room)
    await session.flush()

async def get_room_by_code_for_update(
    session: AsyncSession,
    room_code: str,
) -> Room | None:
    statement = (
        select(Room)
        .where(Room.code == room_code)
        .with_for_update()
    )

    result = await session.execute(statement)
    return result.scalar_one_or_none()