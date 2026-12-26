
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

import uuid
from app.core.exceptions import (
    HostTransferForbiddenError,
    InvalidHostTransferTargetError,
)

from app.repositories.game_repository import (
    has_unfinished_game_for_room,
)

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

from datetime import datetime, timezone

from app.core.exceptions import (
    RoomNotFoundError,
    MembershipNotFoundError,
    MembershipAlreadyLeftError,
)

from app.repositories.membership_repository import (
    get_memberships_by_room_id,
    get_membership_by_id_for_room,
)

from app.schemas.room import RoomLeaveResponse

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
            membership_id=membership.id,
            display_name=membership.display_name,
            status=membership.status,
            is_host=membership.id == room.host_membership_id,
        )
        for membership in memberships
        if membership.status != "left"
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

async def leave_room(
    session: AsyncSession,
    room_code: str,
    membership_id: uuid.UUID,
) -> RoomLeaveResponse:

    async with session.begin():

        # 1. Lock the room before changing membership or host state.
        room = await get_room_by_code_for_update(
            session=session,
            room_code=room_code,
        )

        if room is None:
            raise RoomNotFoundError("Room not found.")

        # 2. Retrieve the authenticated membership again.
        membership = await get_membership_by_id_for_room(
            session=session,
            membership_id=membership_id,
            room_id=room.id,
        )

        if membership is None:
            raise MembershipNotFoundError(
                "Membership does not belong to this room."
            )

        if membership.status == "left":
            raise MembershipAlreadyLeftError(
                "You have already left this room."
            )

        # 3. Mark the membership as permanently left.
        membership.status = "left"
        membership.left_at = datetime.now(timezone.utc)

        await session.flush()

        # 4. Reassign host if the departing player was the host.
        host_reassigned = False

        if room.host_membership_id == membership.id:

            memberships = await get_memberships_by_room_id(
                session=session,
                room_id=room.id,
            )

            eligible_players = [
                player
                for player in memberships
                if player.status == "connected"
                and player.id != membership.id
            ]

            # Deterministic selection:
            # earliest join time, then UUID as a tie-breaker.
            eligible_players.sort(
                key=lambda player: (
                    player.joined_at,
                    str(player.id),
                )
            )

            if eligible_players:
                room.host_membership_id = eligible_players[0].id
                host_reassigned = True
            else:
                room.host_membership_id = None

        # 5. Determine whether the room is eligible for cleanup.
        remaining_memberships = await get_memberships_by_room_id(
            session=session,
            room_id=room.id,
        )


        no_active_members = not any(
            player.status != "left"
            for player in remaining_memberships
        )

        has_unfinished_game = await has_unfinished_game_for_room(
            session=session,
            room_id=room.id,
        )

        cleanup_eligible = (
            no_active_members
            and not has_unfinished_game
        )

        await session.flush()

        return RoomLeaveResponse(
            room_code=room.code,
            membership_status="left",
            host_reassigned=host_reassigned,
            cleanup_eligible=cleanup_eligible,
        )


async def transfer_room_host(
    session: AsyncSession,
    room_code: str,
    current_membership_id: uuid.UUID,
    target_membership_id: uuid.UUID,
) -> Room:
    async with session.begin():

        room = await get_room_by_code_for_update(
            session=session,
            room_code=room_code,
        )

        if room is None:
            raise RoomNotFoundError("Room not found.")

        # Only the current host can transfer ownership.
        if room.host_membership_id != current_membership_id:
            raise HostTransferForbiddenError(
                "Only the current host can transfer ownership."
            )

        # Find the target inside this room.
        target = await get_membership_by_id_for_room(
            session=session,
            membership_id=target_membership_id,
            room_id=room.id,
        )

        if target is None or target.status != "connected":
            raise InvalidHostTransferTargetError(
                "Target player must be a connected member of this room."
            )

        if target.id == current_membership_id:
            raise InvalidHostTransferTargetError(
                "You are already the host."
            )

        room.host_membership_id = target.id

        await session.flush()

        return room


async def disconnect_room_member(
    session: AsyncSession,
    room_code: str,
    membership_id: uuid.UUID,
) -> None:
    async with session.begin():
        room = await get_room_by_code_for_update(
            session=session,
            room_code=room_code,
        )

        if room is None:
            raise RoomNotFoundError("Room not found.")

        membership = await get_membership_by_id_for_room(
            session=session,
            membership_id=membership_id,
            room_id=room.id,
        )

        if membership is None:
            raise MembershipNotFoundError(
                "Membership does not belong to this room."
            )

        # A delayed disconnect event must not undo a permanent leave.
        if membership.status == "left":
            return

        # Preserve the original disconnect timestamp on repeated events.
        if membership.status == "connected":
            membership.status = "disconnected"
            membership.disconnected_at = datetime.now(timezone.utc)

        await session.flush()


async def reconnect_room_member(
    session: AsyncSession,
    room_code: str,
    membership_id: uuid.UUID,
) -> RoomMembership:
    async with session.begin():
        room = await get_room_by_code_for_update(
            session=session,
            room_code=room_code,
        )

        if room is None:
            raise RoomNotFoundError("Room not found.")

        if room.status == "closed":
            raise RoomClosedError("This room is closed.")

        membership = await get_membership_by_id_for_room(
            session=session,
            membership_id=membership_id,
            room_id=room.id,
        )

        if membership is None:
            raise MembershipNotFoundError(
                "Membership does not belong to this room."
            )

        if membership.status == "left":
            raise MembershipAlreadyLeftError(
                "A departed player cannot reconnect."
            )

        membership.status = "connected"
        membership.disconnected_at = None

        await session.flush()

        return membership
