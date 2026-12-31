
import pytest

from async_asgi_testclient import TestClient

from app.main import app as fastapi_app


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

        # Join as a second player.
        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Second Player"},
        )

        assert join_response.status_code == 200
        player_token = join_response.json()["session_token"]

        async def get_ticket(token):
            response = await client.post(
                f"/api/v1/rooms/{room_code}/ws-ticket",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert response.status_code == 200
            return response.json()["ticket"]

        host_ticket_two = await get_ticket(host_token)
        player_ticket = await get_ticket(player_token)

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
                        # Close the host's first tab.
                        await host_tab_one.close()

                        # The host's second tab must still work.
                        await host_tab_two.send_json({
                            "type": "connection.ping",
                            "payload": {},
                        })

                        response = await host_tab_two.receive_json()
                        assert response["type"] == "connection.pong"

                        # The second player must also remain connected.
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

        # Leave after obtaining the ticket.
        leave_response = await client.post(
            f"/api/v1/rooms/{room_code}/leave",
            headers={"Authorization": f"Bearer {session_token}"},
        )

        assert leave_response.status_code == 200

        # The previously issued ticket must no longer work.
        async with TestClient(fastapi_app) as ws_client:
            with pytest.raises(Exception):
                async with ws_client.websocket_connect(
                    f"/ws/rooms/{room_code}?ticket={ticket}"
                ):
                    pass
