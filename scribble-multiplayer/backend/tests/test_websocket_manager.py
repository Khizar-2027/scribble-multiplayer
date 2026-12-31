from unittest.mock import AsyncMock

import pytest

from app.websocket.manager import ConnectionManager


@pytest.fixture
def manager():
    return ConnectionManager()


@pytest.fixture
def websocket():
    ws = AsyncMock()
    return ws

@pytest.mark.asyncio
async def test_connect_registers_websocket(manager, websocket):
    await manager.connect(
        websocket=websocket,
        room_code="ABC123",
        membership_id="player_1",
    )

    connections = manager.get_room_connections("ABC123")

    assert websocket in connections
    assert len(connections) == 1

@pytest.mark.asyncio
async def test_same_player_can_have_multiple_connections(manager):
    websocket_1 = AsyncMock()
    websocket_2 = AsyncMock()

    await manager.connect(websocket_1, "ABC123", "player_1")
    await manager.connect(websocket_2, "ABC123", "player_1")

    connections = manager.get_room_connections("ABC123")

    assert len(connections) == 2

@pytest.mark.asyncio
async def test_disconnect_removes_websocket(manager):
    websocket = AsyncMock()

    await manager.connect(websocket, "ABC123", "player_1")
    await manager.disconnect(websocket, "ABC123", "player_1")

    connections = manager.get_room_connections("ABC123")

    assert websocket not in connections
    assert connections == []

@pytest.mark.asyncio
async def test_disconnect_one_tab_preserves_other_tab(manager):
    websocket_1 = AsyncMock()
    websocket_2 = AsyncMock()

    await manager.connect(websocket_1, "ABC123", "player_1")
    await manager.connect(websocket_2, "ABC123", "player_1")

    await manager.disconnect(websocket_1, "ABC123", "player_1")

    connections = manager.get_room_connections("ABC123")

    assert websocket_1 not in connections
    assert websocket_2 in connections
    assert len(connections) == 1

@pytest.mark.asyncio
async def test_disconnect_last_connection_removes_room(manager):
    websocket = AsyncMock()

    await manager.connect(websocket, "ABC123", "player_1")
    await manager.disconnect(websocket, "ABC123", "player_1")

    assert "ABC123" not in manager.connections


@pytest.mark.asyncio
async def test_broadcast_sends_message_to_all_connections(manager):
    websocket_1 = AsyncMock()
    websocket_2 = AsyncMock()

    await manager.connect(websocket_1, "ABC123", "player_1")
    await manager.connect(websocket_2, "ABC123", "player_2")

    message = {
        "type": "connection.pong",
        "payload": {},
    }

    await manager.broadcast("ABC123", message)

    websocket_1.send_json.assert_awaited_once_with(message)
    websocket_2.send_json.assert_awaited_once_with(message)


@pytest.mark.asyncio
async def test_broadcast_continues_when_one_connection_fails(manager):
    websocket_1 = AsyncMock()
    websocket_2 = AsyncMock()

    websocket_1.send_json.side_effect = RuntimeError("Connection closed")

    await manager.connect(websocket_1, "ABC123", "player_1")
    await manager.connect(websocket_2, "ABC123", "player_2")

    message = {"type": "connection.pong", "payload": {}}

    await manager.broadcast("ABC123", message)

    websocket_1.send_json.assert_awaited_once_with(message)
    websocket_2.send_json.assert_awaited_once_with(message)

    assert websocket_1 not in manager.get_room_connections("ABC123")
    assert websocket_2 in manager.get_room_connections("ABC123")


@pytest.mark.asyncio
async def test_send_personal_only_targets_selected_membership(manager):
    websocket_1 = AsyncMock()
    websocket_2 = AsyncMock()
    websocket_3 = AsyncMock()

    await manager.connect(websocket_1, "ABC123", "player_1")
    await manager.connect(websocket_2, "ABC123", "player_1")
    await manager.connect(websocket_3, "ABC123", "player_2")

    message = {
        "type": "connection.pong",
        "payload": {},
    }

    await manager.send_personal("ABC123", "player_1", message)

    websocket_1.send_json.assert_awaited_once_with(message)
    websocket_2.send_json.assert_awaited_once_with(message)
    websocket_3.send_json.assert_not_awaited()

@pytest.mark.asyncio
async def test_personal_message_removes_failed_connection(manager):
    websocket_1 = AsyncMock()
    websocket_2 = AsyncMock()

    websocket_1.send_json.side_effect = RuntimeError("Connection closed")

    await manager.connect(websocket_1, "ABC123", "player_1")
    await manager.connect(websocket_2, "ABC123", "player_2")

    message = {"type": "connection.pong", "payload": {}}

    await manager.send_personal("ABC123", "player_1", message)

    assert websocket_1 not in manager.get_room_connections("ABC123")
    assert websocket_2 in manager.get_room_connections("ABC123")