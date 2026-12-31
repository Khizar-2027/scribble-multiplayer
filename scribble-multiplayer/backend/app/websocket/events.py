from typing import Any, TypedDict


class WebSocketEvent(TypedDict):
    type: str
    payload: dict[str, Any]


CONNECTION_PING = "connection.ping"
CONNECTION_PONG = "connection.pong"
ERROR = "error"


def create_event(
    event_type: str,
    payload: dict[str, Any] | None = None,
) -> WebSocketEvent:
    return {
        "type": event_type,
        "payload": payload or {},
    }