from sqlalchemy.ext.asyncio import AsyncSession

from app.models.room import Room
from app.models.room_membership import RoomMembership

from app.repositories.room_repository import create_room
from app.repositories.membership_repository import create_membership

from sqlalchemy.exc import IntegrityError

async def create_room_with_host(
    session: AsyncSession,
    room_code: str,
    host_display_name: str,
    session_token_hash: str,
) -> Room:

    try:
        async with session.begin():
            room = Room(
                code=room_code,
                status="waiting",
                max_players=8,
                host_membership_id=None,
            )

            await create_room(session, room)

            membership = RoomMembership(
                room_id=room.id,
                display_name=host_display_name,
                session_token_hash=session_token_hash,
                status="connected",
            )

            await create_membership(session, membership)

            room.host_membership_id = membership.id
            await session.flush()

    except IntegrityError as exc:
        raise ValueError(
            "Room creation failed because a database constraint was violated."
        ) from exc

    return room    