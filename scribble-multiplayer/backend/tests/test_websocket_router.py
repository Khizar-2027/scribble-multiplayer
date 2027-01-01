
import pytest

from async_asgi_testclient import TestClient

from app.main import app as fastapi_app
from app.websocket.router import manager

import asyncio

async def create_room_and_ticket(client, display_name="Host Player"):
    """Create a room and obtain a temporary WebSocket ticket."""
    create_response = await client.post(
        "/api/v1/rooms",
        json={
            "display_name": display_name,
            "max_players": 4,
        },
    )

    assert create_response.status_code == 201

    room_data = create_response.json()
    room_code = room_data["room_code"]
    session_token = room_data["session_token"]

    ticket_response = await client.post(
        f"/api/v1/rooms/{room_code}/ws-ticket",
        headers={"Authorization": f"Bearer {session_token}"},
    )

    assert ticket_response.status_code == 200

    return room_code, session_token, ticket_response.json()["ticket"]


async def get_websocket_ticket(client, room_code, session_token):
    """Generate a new single-use WebSocket ticket."""
    response = await client.post(
        f"/api/v1/rooms/{room_code}/ws-ticket",
        headers={"Authorization": f"Bearer {session_token}"},
    )

    assert response.status_code == 200
    return response.json()["ticket"]

async def wait_for_connection_count(
    room_code,
    membership_id,
    expected_count,
    timeout=2.0,
):
    """Wait until the connection manager reaches the expected count."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout

    while loop.time() < deadline:
        connections = manager.connections.get(room_code, {})
        player_connections = connections.get(membership_id, set())

        if len(player_connections) == expected_count:
            return

        await asyncio.sleep(0.01)

    connections = manager.connections.get(room_code, {})
    actual_count = len(connections.get(membership_id, set()))

    raise AssertionError(
        f"Expected {expected_count} connections, "
        f"but found {actual_count}."
    )

@pytest.mark.asyncio
async def test_valid_ticket_establishes_websocket_connection(api_client):
    async with api_client as client:
        room_code, _, ticket = await create_room_and_ticket(client)

        async with TestClient(fastapi_app) as ws_client:
            async with ws_client.websocket_connect(
                f"/ws/rooms/{room_code}?ticket={ticket}"
            ) as websocket:
                assert websocket is not None


@pytest.mark.asyncio
async def test_websocket_ping_receives_pong(api_client):
    async with api_client as client:
        room_code, _, ticket = await create_room_and_ticket(client)

        async with TestClient(fastapi_app) as ws_client:
            async with ws_client.websocket_connect(
                f"/ws/rooms/{room_code}?ticket={ticket}"
            ) as websocket:
                await websocket.send_json({
                    "type": "connection.ping",
                    "payload": {},
                })

                response = await websocket.receive_json()

                assert response["type"] == "connection.pong"


@pytest.mark.asyncio
async def test_invalid_ticket_is_rejected():
    async with TestClient(fastapi_app) as ws_client:
        with pytest.raises(Exception):
            async with ws_client.websocket_connect(
                "/ws/rooms/ABC123?ticket=invalid-ticket"
            ):
                pass


@pytest.mark.asyncio
async def test_websocket_rejects_malformed_json(api_client):
    async with api_client as client:
        room_code, _, ticket = await create_room_and_ticket(client)

        async with TestClient(fastapi_app) as ws_client:
            async with ws_client.websocket_connect(
                f"/ws/rooms/{room_code}?ticket={ticket}"
            ) as websocket:
                await websocket.send_text("{invalid json")

                response = await websocket.receive_json()

                assert response["type"] == "error"
                assert response["payload"]["message"] == (
                    "Invalid JSON message."
                )


@pytest.mark.asyncio
async def test_websocket_rejects_non_object_json(api_client):
    async with api_client as client:
        room_code, _, ticket = await create_room_and_ticket(client)

        async with TestClient(fastapi_app) as ws_client:
            async with ws_client.websocket_connect(
                f"/ws/rooms/{room_code}?ticket={ticket}"
            ) as websocket:
                await websocket.send_text('["not", "an", "object"]')

                response = await websocket.receive_json()

                assert response["type"] == "error"
                assert response["payload"]["message"] == (
                    "Message must be a JSON object."
                )


@pytest.mark.asyncio
async def test_websocket_rejects_oversized_message(api_client):
    async with api_client as client:
        room_code, _, ticket = await create_room_and_ticket(client)

        async with TestClient(fastapi_app) as ws_client:
            async with ws_client.websocket_connect(
                f"/ws/rooms/{room_code}?ticket={ticket}"
            ) as websocket:
                await websocket.send_text("x" * 65537)

                response = await websocket.receive_json()

                assert response["type"] == "error"
                assert response["payload"]["message"] == (
                    "Message too large."
                )


@pytest.mark.asyncio
async def test_multiple_connections_survive_independent_disconnects(
    api_client,
):
    async with api_client as client:
        room_code, host_token, host_ticket_one = (
            await create_room_and_ticket(client)
        )

        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Second Player"},
        )

        assert join_response.status_code == 200
        player_token = join_response.json()["session_token"]

        host_ticket_two = await get_websocket_ticket(
            client, room_code, host_token
        )
        player_ticket = await get_websocket_ticket(
            client, room_code, player_token
        )

        async with TestClient(fastapi_app) as ws_client:
            async with ws_client.websocket_connect(
                f"/ws/rooms/{room_code}?ticket={host_ticket_one}"
            ) as host_tab_one:
                async with ws_client.websocket_connect(
                    f"/ws/rooms/{room_code}?ticket={host_ticket_two}"
                ) as host_tab_two:
                    async with ws_client.websocket_connect(
                        f"/ws/rooms/{room_code}?ticket={player_ticket}"
                    ) as second_player:

                        await host_tab_one.close()

                        await host_tab_two.send_json({
                            "type": "connection.ping",
                            "payload": {},
                        })

                        response = await host_tab_two.receive_json()
                        assert response["type"] == "connection.pong"

                        await second_player.send_json({
                            "type": "connection.ping",
                            "payload": {},
                        })

                        response = await second_player.receive_json()
                        assert response["type"] == "connection.pong"


@pytest.mark.asyncio
async def test_ticket_cannot_be_used_after_player_leaves(api_client):
    async with api_client as client:
        room_code, session_token, ticket = (
            await create_room_and_ticket(client)
        )

        leave_response = await client.post(
            f"/api/v1/rooms/{room_code}/leave",
            headers={"Authorization": f"Bearer {session_token}"},
        )

        assert leave_response.status_code == 200

        async with TestClient(fastapi_app) as ws_client:
            with pytest.raises(Exception):
                async with ws_client.websocket_connect(
                    f"/ws/rooms/{room_code}?ticket={ticket}"
                ):
                    pass


@pytest.mark.asyncio
async def test_new_player_join_broadcasts_to_existing_players(api_client):
    async with api_client as client:
        room_code, _, host_ticket = await create_room_and_ticket(client)

        async with TestClient(fastapi_app) as ws_client:
            async with ws_client.websocket_connect(
                f"/ws/rooms/{room_code}?ticket={host_ticket}"
            ) as host_websocket:

                join_response = await client.post(
                    f"/api/v1/rooms/{room_code}/join",
                    json={"display_name": "Second Player"},
                )

                assert join_response.status_code == 200

                joined_player = join_response.json()["player"]

                joined_event = await host_websocket.receive_json()

                assert joined_event["type"] == "player.joined"
                assert joined_event["payload"]["player_id"] == str(
                    joined_player["membership_id"]
                )
                assert joined_event["payload"]["display_name"] == (
                    "Second Player"
                )

                room_event = await host_websocket.receive_json()

                assert room_event["type"] == "room.updated"
                assert room_event["payload"]["room_code"] == room_code
                assert room_event["payload"]["player_count"] == 2


@pytest.mark.asyncio
async def test_final_socket_disconnect_broadcasts_player_disconnected(
    api_client,
):
    async with api_client as client:
        room_code, _, host_ticket = await create_room_and_ticket(client)

        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Second Player"},
        )

        assert join_response.status_code == 200

        second_player = join_response.json()

        second_ticket = await get_websocket_ticket(
            client,
            room_code,
            second_player["session_token"],
        )

        async with TestClient(fastapi_app) as ws_client:
            async with ws_client.websocket_connect(
                f"/ws/rooms/{room_code}?ticket={host_ticket}"
            ) as host_ws:

                async with ws_client.websocket_connect(
                    f"/ws/rooms/{room_code}?ticket={second_ticket}"
                ):
                    pass

                event = await host_ws.receive_json()

                assert event["type"] == "player.disconnected"
                assert event["payload"]["display_name"] == "Second Player"



@pytest.mark.asyncio
async def test_first_tab_disconnect_does_not_broadcast_offline(
    api_client,
):
    async with api_client as client:
        room_code, _, host_ticket = await create_room_and_ticket(client)

        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Second Player"},
        )

        assert join_response.status_code == 200

        second_player = join_response.json()
        membership_id = str(second_player["player"]["membership_id"])

        # Each browser tab receives its own single-use ticket.
        second_ticket_one = await get_websocket_ticket(
            client,
            room_code,
            second_player["session_token"],
        )

        second_ticket_two = await get_websocket_ticket(
            client,
            room_code,
            second_player["session_token"],
        )

        async with TestClient(fastapi_app) as ws_client:
            async with ws_client.websocket_connect(
                f"/ws/rooms/{room_code}?ticket={host_ticket}"
            ) as host_ws:

                async with ws_client.websocket_connect(
                    f"/ws/rooms/{room_code}?ticket={second_ticket_one}"
                ):

                    async with ws_client.websocket_connect(
                        f"/ws/rooms/{room_code}?ticket={second_ticket_two}"
                    ):
                        # Both tabs are connected.
                        await wait_for_connection_count(
                            room_code,
                            membership_id,
                            2,
                        )

                    # Wait for the inner tab's disconnect handler.
                    await wait_for_connection_count(
                        room_code,
                        membership_id,
                        1,
                    )

                    # The remaining tab must still work.
                    room_response = await client.get(
                        f"/api/v1/rooms/{room_code}"
                    )

                    assert room_response.status_code == 200

                    room_data = room_response.json()

                    player = next(
                        player
                        for player in room_data["players"]
                        if str(player["membership_id"]) == membership_id
                    )

                    assert player["status"] == "connected"

                    # Host connection is still operational.
                    await host_ws.send_json({
                        "type": "connection.ping",
                        "payload": {},
                    })

                    response = await host_ws.receive_json()

                    assert response["type"] == "connection.pong"


@pytest.mark.asyncio
async def test_player_reconnect_broadcasts_reconnected_event():
    async with TestClient(fastapi_app) as client:
        # Create room and host connection.
        room_code, host_token, host_ticket = await create_room_and_ticket(client)

        # Join second player.
        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Second Player"},
        )
        assert join_response.status_code == 200

        player_token = join_response.json()["session_token"]
        player_ticket = await get_websocket_ticket(
            client, room_code, player_token
        )

        async with client.websocket_connect(
            f"/ws/rooms/{room_code}?ticket={host_ticket}"
        ) as host_ws:

            # Player connects.
            async with client.websocket_connect(
                f"/ws/rooms/{room_code}?ticket={player_ticket}"
            ):
                pass

            # Host should receive the disconnect event.
            disconnected_event = await host_ws.receive_json()

            assert disconnected_event["type"] == "player.disconnected"

            # Obtain a fresh single-use ticket.
            new_ticket = await get_websocket_ticket(
                client, room_code, player_token
            )

            # Player reconnects using the new ticket.
            async with client.websocket_connect(
                f"/ws/rooms/{room_code}?ticket={new_ticket}"
            ):
                reconnected_event = await host_ws.receive_json()

                assert reconnected_event["type"] == "player.reconnected"
                assert reconnected_event["payload"]["display_name"] == "Second Player"

                # Confirm the database status was restored.
                room_response = await client.get(
                    f"/api/v1/rooms/{room_code}"
                )
                assert room_response.status_code == 200

                players = room_response.json()["players"]
                second_player = next(
                    player
                    for player in players
                    if player["display_name"] == "Second Player"
                )

                assert second_player["status"] == "connected"   