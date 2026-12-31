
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
    
    # 1. Validate and consume the temporary ticket.
    membership_id = await ticket_manager.consume_ticket(
        ticket=ticket,
        room_code=room_code,
    )

    if membership_id is None:
        await websocket.close(code=1008)
        return

    # 2. Revalidate the membership against the database.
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

    if membership is None or membership.status != "connected":
        await websocket.close(code=1008)
        return

    await session.close()

    # 3. Accept and register the connection.
    await manager.connect(
        websocket=websocket,
        room_code=room_code,
        membership_id=str(membership_id),
    )

    try:
        while True:
            raw_message = await websocket.receive_text()

            if len(raw_message.encode("utf-8")) > 65536:
                await websocket.send_json(
                    create_event(
                        ERROR,
                        {"message": "Message too large."},
                    )
                )
                continue

            try:
                message = json.loads(raw_message)
            except json.JSONDecodeError:
                await websocket.send_json(
                    create_event(
                        ERROR,
                        {"message": "Invalid JSON message."},
                    )
                )
                continue

            if not isinstance(message, dict):
                await websocket.send_json(
                    create_event(
                        ERROR,
                        {"message": "Message must be a JSON object."},
                    )
                )
                continue

            if message.get("type") == CONNECTION_PING:
                await websocket.send_json(
                    create_event(CONNECTION_PONG)
                )
            else:
                await websocket.send_json(
                    create_event(
                        ERROR,
                        {"message": "Unknown event type."},
                    )
                )

    except WebSocketDisconnect:
        pass

    finally:
        await manager.disconnect(
            websocket=websocket,
            room_code=room_code,
            membership_id=str(membership_id),
        )
