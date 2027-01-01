
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.room import RoomLeaveResponse

from app.services.room_service import leave_room

import uuid

from app.services.room_service import reconnect_room_member

from app.api.deps import (
    get_db,
    get_authenticated_membership
    )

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
    MembershipNotFoundError,
    MembershipAlreadyLeftError,
)

from app.schemas.room import HostTransferRequest
from app.services.room_service import transfer_room_host
from app.core.exceptions import (
    HostTransferForbiddenError,
    InvalidHostTransferTargetError,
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

from app.schemas.room import WebSocketTicketResponse
from app.api.deps import get_authenticated_membership
from app.websocket.ticket import ticket_manager

from app.websocket.router import manager
from app.websocket.events import (
    PLAYER_JOINED,
    ROOM_UPDATED,
    create_event,
    create_player_payload,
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
            membership_id=host.id,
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

    # Notify existing players that someone joined.
    await manager.broadcast(
        room_code=room.code,
        message=create_event(
            PLAYER_JOINED,
            create_player_payload(
                membership_id=str(membership.id),
                display_name=membership.display_name,
            ),
        ),
    )

    # Notify existing players about updated room information.
    await manager.broadcast(
        room_code=room.code,
        message=create_event(
            ROOM_UPDATED,
            {
                "room_code": room.code,
                "status": room.status,
                "player_count": player_count,
            },
        ),
    )

    return RoomJoinResponse(
        room_code=room.code,
        room_status=room.status,
        player=PlayerResponse(
            membership_id=membership.id,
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

@router.post(
    "/{code}/leave",
    response_model=RoomLeaveResponse,
    status_code=status.HTTP_200_OK,
)
async def leave_room_endpoint(
    code: str,
    membership_id: uuid.UUID = Depends(
        get_authenticated_membership
    ),
    session: AsyncSession = Depends(get_db),
):
    try:
        return await leave_room(
            session=session,
            room_code=code,
            membership_id=membership_id,
        )

    except RoomNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc)
        )

    except MembershipNotFoundError as exc:
        raise HTTPException

@router.patch("/{code}/host")
async def transfer_room_host_endpoint(
    code: str,
    request: HostTransferRequest,
    membership_id: uuid.UUID = Depends(get_authenticated_membership),
    session: AsyncSession = Depends(get_db),
):
    try:
        await transfer_room_host(
            session=session,
            room_code=code,
            current_membership_id=membership_id,
            target_membership_id=request.target_membership_id,
        )

        return {
            "room_code": code,
            "host_membership_id": request.target_membership_id,
            "message": "Host ownership transferred successfully.",
        }

    except RoomNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )

    except HostTransferForbiddenError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        )

    except InvalidHostTransferTargetError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )


@router.post(
    "/{code}/reconnect",
    response_model=RoomDetailsResponse,
)
async def reconnect_room_endpoint(
    code: str,
    membership_id: uuid.UUID = Depends(get_authenticated_membership),
    session: AsyncSession = Depends(get_db),
):
    try:
        await reconnect_room_member(
            session=session,
            room_code=code,
            membership_id=membership_id,
        )

        return await get_room_details(
            session=session,
            room_code=code,
        )

    except RoomNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    except MembershipNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    except MembershipAlreadyLeftError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    except RoomClosedError as exc:
        raise HTTPException(status_code=409, detail=str(exc))



@router.post(
    "/{code}/ws-ticket",
    response_model=WebSocketTicketResponse,
)
async def create_websocket_ticket(
    code: str,
    membership_id: uuid.UUID = Depends(get_authenticated_membership),
):
    ticket = await ticket_manager.create_ticket(
        room_code=code,
        membership_id=membership_id,
    )

    return WebSocketTicketResponse(
        ticket=ticket,
        expires_in=60,
    )