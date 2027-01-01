
from app.websocket.events import (
    PLAYER_JOINED,
    PLAYER_DISCONNECTED,
    PLAYER_RECONNECTED,
    ROOM_UPDATED,
    create_event,
    create_player_payload,
)


def test_presence_event_names():
    assert PLAYER_JOINED == "player.joined"
    assert PLAYER_DISCONNECTED == "player.disconnected"
    assert PLAYER_RECONNECTED == "player.reconnected"
    assert ROOM_UPDATED == "room.updated"


def test_player_payload_contains_only_public_information():
    payload = create_player_payload(
        membership_id="membership-123",
        display_name="Player A",
    )

    assert payload == {
        "player_id": "membership-123",
        "display_name": "Player A",
    }

    assert "session_token" not in payload
    assert "session_token_hash" not in payload


def test_presence_event_uses_standard_envelope():
    event = create_event(
        PLAYER_JOINED,
        create_player_payload(
            membership_id="membership-123",
            display_name="Player A",
        ),
    )

    assert event == {
        "type": "player.joined",
        "payload": {
            "player_id": "membership-123",
            "display_name": "Player A",
        },
    }
