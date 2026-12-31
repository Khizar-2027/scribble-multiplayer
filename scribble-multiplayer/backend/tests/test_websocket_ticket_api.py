
import pytest


@pytest.mark.asyncio
async def test_create_websocket_ticket(api_client):
    async with api_client as client:

        # Create a room.
        create_response = await client.post(
            "/api/v1/rooms",
            json={
                "display_name": "Host Player",
                "max_players": 4,
            },
        )

        assert create_response.status_code == 201

        room_data = create_response.json()

        room_code = room_data["room_code"]
        session_token = room_data["session_token"]

        # Request a WebSocket ticket.
        response = await client.post(
            f"/api/v1/rooms/{room_code}/ws-ticket",
            headers={
                "Authorization": f"Bearer {session_token}"
            },
        )

        assert response.status_code == 200

        data = response.json()

        assert isinstance(data["ticket"], str)
        assert len(data["ticket"]) > 20
        assert data["expires_in"] == 60

        # Credentials must never be exposed.
        assert "session_token" not in data
        assert "session_token_hash" not in data


@pytest.mark.asyncio
async def test_websocket_ticket_requires_authentication(api_client):
    async with api_client as client:

        response = await client.post(
            "/api/v1/rooms/ABC123/ws-ticket",
        )

        assert response.status_code == 401


@pytest.mark.asyncio
async def test_websocket_ticket_rejects_invalid_token(api_client):
    async with api_client as client:

        response = await client.post(
            "/api/v1/rooms/ABC123/ws-ticket",
            headers={
                "Authorization": "Bearer invalid-token"
            },
        )

        assert response.status_code == 401



@pytest.mark.asyncio
async def test_departed_player_cannot_obtain_websocket_ticket(api_client):
    async with api_client as client:

        # Create room.
        create_response = await client.post(
            "/api/v1/rooms",
            json={
                "display_name": "Host Player",
                "max_players": 4,
            },
        )

        assert create_response.status_code == 201

        room_code = create_response.json()["room_code"]

        # Join as another player.
        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Second Player"},
        )

        assert join_response.status_code == 200

        player_token = join_response.json()["session_token"]

        # Player leaves.
        leave_response = await client.post(
            f"/api/v1/rooms/{room_code}/leave",
            headers={
                "Authorization": f"Bearer {player_token}"
            },
        )

        assert leave_response.status_code == 200
        assert leave_response.json()["membership_status"] == "left"

        # Departed player tries to obtain a new ticket.
        ticket_response = await client.post(
            f"/api/v1/rooms/{room_code}/ws-ticket",
            headers={
                "Authorization": f"Bearer {player_token}"
            },
        )

        assert ticket_response.status_code == 401

