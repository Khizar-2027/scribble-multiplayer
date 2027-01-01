import json

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings

from app.api.deps import get_db
from app.repositories.room_repository import get_room_by_code
from app.repositories.membership_repository import (
    get_membership_by_id_for_room,
)
from app.websocket.manager import ConnectionManager
from app.websocket.ticket import ticket_manager
from app.websocket.events import (
    CONNECTION_PING,
    CONNECTION_PONG,
    ERROR,
    create_event,
)

from app.services.room_service import (
    disconnect_room_member,
    reconnect_room_member,
)
from app.websocket.events import (
    CONNECTION_PING,
    CONNECTION_PONG,
    ERROR,
    PLAYER_DISCONNECTED,
    PLAYER_RECONNECTED,
    create_event,
    create_player_payload,
)


router = APIRouter()
manager = ConnectionManager()


@router.websocket("/ws/rooms/{room_code}")
async def room_websocket(
    websocket: WebSocket,
    room_code: str,
    ticket: str,
    session: AsyncSession = Depends(get_db),
):
    origin = websocket.headers.get("origin")

    if origin is not None and origin != get_settings().FRONTEND_URL:
        await websocket.close(code=1008)
        return

    membership_id = await ticket_manager.consume_ticket(
        ticket=ticket,
        room_code=room_code,
    )

    if membership_id is None:
        await websocket.close(code=1008)
        return

    room = await get_room_by_code(
        session=session,
        room_code=room_code,
    )

    if room is None:
        await websocket.close(code=1008)
        return

    membership = await get_membership_by_id_for_room(
        session=session,
        membership_id=membership_id,
        room_id=room.id,
    )

    if membership is None or membership.status == "left":
        await websocket.close(code=1008)
        return

    display_name = membership.display_name
    previous_status = membership.status

    await session.close()

    membership_id_str = str(membership_id)

    # Register this socket. True means this is the player's first
    # active socket in this room.
    is_first_connection = await manager.connect(
        websocket=websocket,
        room_code=room_code,
        membership_id=membership_id_str,
    )

    # A disconnected player has returned.

    if is_first_connection and previous_status == "disconnected":
        await reconnect_room_member(
            session=session,
            room_code=room_code,
            membership_id=membership_id,
        )

        await manager.broadcast(
            room_code,
            create_event(
                PLAYER_RECONNECTED,
                create_player_payload(
                    membership_id=membership_id_str,
                    display_name=display_name,
                ),
            ),
        )

    try:
        while True:
            raw_message = await websocket.receive_text()

            if len(raw_message.encode("utf-8")) > 65536:
                await websocket.send_json(
                    create_event(ERROR, {"message": "Message too large."})
                )
                continue

            try:
                message = json.loads(raw_message)
            except json.JSONDecodeError:
                await websocket.send_json(
                    create_event(ERROR, {"message": "Invalid JSON message."})
                )
                continue

            if not isinstance(message, dict):
                await websocket.send_json(
                    create_event(ERROR, {"message": "Message must be a JSON object."})
                )
                continue

            if message.get("type") == CONNECTION_PING:
                await websocket.send_json(create_event(CONNECTION_PONG))
            else:
                await websocket.send_json(
                    create_event(ERROR, {"message": "Unknown event type."})
                )

    except WebSocketDisconnect:
        pass

    finally:
        is_final_connection = await manager.disconnect(
            websocket=websocket,
            room_code=room_code,
            membership_id=membership_id_str,
        )

        if is_final_connection:
            await disconnect_room_member(
                session=session,
                room_code=room_code,
                membership_id=membership_id,
            )


            await manager.broadcast(
                room_code,
                create_event(
                    PLAYER_DISCONNECTED,
                    create_player_payload(
                        membership_id=membership_id_str,
                        display_name=display_name,
                    ),
                ),
            )
