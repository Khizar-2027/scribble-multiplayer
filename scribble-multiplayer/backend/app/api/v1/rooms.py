
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.room import (
    RoomCreateRequest,
    RoomCreateResponse,
    RoomJoinRequest,
    RoomJoinResponse,
    RoomDetailsResponse,
)

from app.core.exceptions import (
    RoomNotFoundError,
    RoomFullError,
    RoomClosedError,
)

from app.schemas.player import PlayerResponse
from app.services.room_service import (
    create_room_with_host,
    join_room,
    get_room_details,
)
from app.repositories.membership_repository import (
    get_memberships_by_room_id,
)


router = APIRouter(
    prefix="/api/v1/rooms",
    tags=["Rooms"],
)


@router.post(
    "",
    response_model=RoomCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_room(
    request: RoomCreateRequest,
    session: AsyncSession = Depends(get_db),
):
    try:
        room, raw_token = await create_room_with_host(
            session=session,
            host_display_name=request.display_name,
            max_players=request.max_players,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )

    memberships = await get_memberships_by_room_id(session, room.id)

    host = next(
        membership
        for membership in memberships
        if membership.id == room.host_membership_id
    )

    return RoomCreateResponse(
        room_code=room.code,
        room_status=room.status,
        host=PlayerResponse(
            display_name=host.display_name,
            status=host.status,
            is_host=True,
        ),
        max_players=room.max_players,
        player_count=1,
        session_token=raw_token,
    )


@router.post(
    "/{code}/join",
    response_model=RoomJoinResponse,
)
async def join_room_endpoint(
    code: str,
    request: RoomJoinRequest,
    session: AsyncSession = Depends(get_db),
):
    try:
        room, membership, raw_token = await join_room(
            session=session,
            room_code=code.upper(),
            display_name=request.display_name,
        )
    except RoomNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )

    except (RoomFullError, RoomClosedError) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )

    memberships = await get_memberships_by_room_id(session, room.id)

    player_count = sum(
        membership_item.status != "left"
        for membership_item in memberships
    )

    return RoomJoinResponse(
        room_code=room.code,
        room_status=room.status,
        player=PlayerResponse(
            display_name=membership.display_name,
            status=membership.status,
            is_host=False,
        ),
        player_count=player_count,
        session_token=raw_token,
    )


@router.get(
    "/{code}",
    response_model=RoomDetailsResponse,
)
async def get_room(
    code: str,
    session: AsyncSession = Depends(get_db),
):
    try:
        return await get_room_details(
            session=session,
            room_code=code.upper(),
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )
