import uuid


from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.room_membership import RoomMembership
from app.models.room import Room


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

async def get_membership_by_room_code_and_token_hash(
    session: AsyncSession,
    room_code: str,
    token_hash: str,
) -> RoomMembership | None:
    statement = (
        select(RoomMembership)
        .join(
            Room,
            RoomMembership.room_id == Room.id,
        )
        .where(
            Room.code == room_code,
            RoomMembership.session_token_hash == token_hash,
        )
    )

    result = await session.execute(statement)

    return result.scalar_one_or_none()


async def get_membership_by_id_for_room(
    session: AsyncSession,
    membership_id: uuid.UUID,
    room_id: uuid.UUID,
) -> RoomMembership | None:
    statement = select(RoomMembership).where(
        RoomMembership.id == membership_id,
        RoomMembership.room_id == room_id,
    )

    result = await session.execute(statement)

    return result.scalar_one_or_none()