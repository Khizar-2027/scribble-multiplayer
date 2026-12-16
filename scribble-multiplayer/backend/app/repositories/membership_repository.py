import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.room_membership import RoomMembership


async def create_membership(
    session: AsyncSession,
    membership: RoomMembership,
) -> RoomMembership:
    session.add(membership)
    await session.flush()
    return membership


async def get_memberships_by_room_id(
    session: AsyncSession,
    room_id: uuid.UUID,
) -> list[RoomMembership]:
    statement = select(RoomMembership).where(
        RoomMembership.room_id == room_id
    )
    result = await session.execute(statement)
    return result.scalars().all()


async def update_membership_status(
    session: AsyncSession,
    membership: RoomMembership,
    new_status: str,
) -> RoomMembership:
    membership.status = new_status
    await session.flush()
    return membership