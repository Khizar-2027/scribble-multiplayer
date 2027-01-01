from typing import Any, TypedDict


class WebSocketEvent(TypedDict):
    type: str
    payload: dict[str, Any]


CONNECTION_PING = "connection.ping"
CONNECTION_PONG = "connection.pong"
ERROR = "error"

PLAYER_JOINED = "player.joined"
PLAYER_DISCONNECTED = "player.disconnected"
PLAYER_RECONNECTED = "player.reconnected"
ROOM_UPDATED = "room.updated"


def create_event(
    event_type: str,
    payload: dict[str, Any] | None = None,
) -> WebSocketEvent:
    return {
        "type": event_type,
        "payload": payload or {},
    }


def create_player_payload(
    membership_id: str,
    display_name: str,
) -> dict[str, str]:
    return {
        "player_id": membership_id,
        "display_name": display_name,
    }