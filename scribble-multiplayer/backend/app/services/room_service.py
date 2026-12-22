
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.models.room import Room
from app.models.room_membership import RoomMembership

from app.schemas.room import RoomDetailsResponse
from app.schemas.player import PlayerResponse

from app.repositories.room_repository import (
    get_room_by_code,
    get_room_by_code_for_update,
    create_room,
)

from app.repositories.membership_repository import (
    create_membership,
    get_memberships_by_room_id,
)

from app.core.exceptions import (
    RoomNotFoundError,
    RoomFullError,
    RoomClosedError,
)

import secrets
import string
import hashlib


async def create_room_with_host(
    session: AsyncSession,
    host_display_name: str,
    max_players: int = 8,
) -> tuple[Room, str]:

    if not 2 <= max_players <= 8:
        raise ValueError("Room capacity must be between 2 and 8.")

    host_display_name = host_display_name.strip()

    if not 2 <= len(host_display_name) <= 20:
        raise ValueError("Display name must be between 2 and 20 characters.")

    raw_token = generate_session_token()
    token_hash = hash_session_token(raw_token)

    max_attempts = 5

    async with session.begin():

        for attempt in range(max_attempts):

            room_code = await generate_unique_room_code(session)

            try:
                async with session.begin_nested():

                    room = Room(
                        code=room_code,
                        status="waiting",
                        max_players=max_players,
                        host_membership_id=None,
                    )

                    await create_room(session, room)

                    membership = RoomMembership(
                        room_id=room.id,
                        display_name=host_display_name,
                        session_token_hash=token_hash,
                        status="connected",
                    )

                    await create_membership(session, membership)

                    room.host_membership_id = membership.id

                    await session.flush()

                return room, raw_token

            except IntegrityError as exc:

                if not is_room_code_collision(exc):
                    raise

                if attempt == max_attempts - 1:
                    raise RuntimeError(
                        "Could not generate a unique room code."
                    ) from exc

    raise RuntimeError("Room creation failed.")


async def join_room(
    session: AsyncSession,
    room_code: str,
    display_name: str,
) -> tuple[Room, RoomMembership, str]:

    display_name = display_name.strip()

    if not 2 <= len(display_name) <= 20:
        raise ValueError("Display name must be between 2 and 20 characters.")

    raw_token = generate_session_token()
    token_hash = hash_session_token(raw_token)

    async with session.begin():

        room = await get_room_by_code_for_update(
            session,
            room_code,
        )

        if room is None:
            raise RoomNotFoundError("Room not found.")

        if room.status != "waiting":
            raise RoomClosedError("This room is not accepting players.")

        memberships = await get_memberships_by_room_id(
            session,
            room.id,
        )

        active_memberships = [
            membership
            for membership in memberships
            if membership.status != "left"
        ]

        if len(active_memberships) >= room.max_players:
            raise RoomFullError("Room is full.")

        membership = RoomMembership(
            room_id=room.id,
            display_name=display_name,
            session_token_hash=token_hash,
            status="connected",
        )

        await create_membership(session, membership)

    return room, membership, raw_token


async def get_room_details(
    session: AsyncSession,
    room_code: str,
) -> RoomDetailsResponse:

    room = await get_room_by_code(session, room_code)

    if room is None:
        raise RoomNotFoundError("Room not found.")

    memberships = await get_memberships_by_room_id(
        session,
        room.id,
    )

    active_memberships = [
        membership
        for membership in memberships
        if membership.status != "left"
    ]

    players = [
        PlayerResponse(
            display_name=membership.display_name,
            status=membership.status,
            is_host=membership.id == room.host_membership_id,
        )
        for membership in active_memberships
    ]

    return RoomDetailsResponse(
        room_code=room.code,
        status=room.status,
        max_players=room.max_players,
        player_count=len(players),
        players=players,
    )


def is_room_code_collision(exc: IntegrityError) -> bool:

    original_error = exc.orig

    # SQLAlchemy's asyncpg adapter may wrap the actual driver exception.
    driver_error = getattr(original_error, "__cause__", None)

    errors = [original_error, driver_error]

    for error in errors:

        if error is None:
            continue

        diagnostic = getattr(error, "diag", None)

        sqlstate = (
            getattr(error, "sqlstate", None)
            or getattr(error, "pgcode", None)
            or getattr(diagnostic, "sqlstate", None)
        )

        constraint_name = (
            getattr(error, "constraint_name", None)
            or getattr(diagnostic, "constraint_name", None)
        )

        if (
            sqlstate == "23505"
            and constraint_name == "uq_room_code"
        ):
            return True

    return False


def generate_room_code() -> str:

    characters = string.ascii_uppercase + string.digits

    return "".join(
        secrets.choice(characters)
        for _ in range(6)
    )


async def generate_unique_room_code(
    session: AsyncSession,
    max_attempts: int = 5,
) -> str:

    for _ in range(max_attempts):

        room_code = generate_room_code()

        existing_room = await get_room_by_code(
            session,
            room_code,
        )

        if existing_room is None:
            return room_code

    raise RuntimeError("Unable to generate a unique room code.")


def generate_session_token() -> str:

    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:

    return hashlib.sha256(token.encode("utf-8")).hexdigest()
