import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from app.main import app
from app.api.deps import get_db


@pytest.fixture
def api_client(test_engine):
    TestSessionLocal = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async def override_get_db():
        async with TestSessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    yield AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    )

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_complete_room_lifecycle(api_client):
    async with api_client as client:

        # 1. Host creates a room.
        create_response = await client.post(
            "/api/v1/rooms",
            json={
                "display_name": "Host Player",
                "max_players": 4,
            },
        )

        assert create_response.status_code == 201

        created_room = create_response.json()
        room_code = created_room["room_code"]

        assert created_room["host"]["display_name"] == "Host Player"
        assert created_room["host"]["is_host"] is True
        assert created_room["player_count"] == 1
        assert created_room["session_token"]

        # Security: raw token is returned, hash is never exposed.
        assert "session_token" in created_room
        assert "session_token_hash" not in str(created_room)

        # 2. Host retrieves room details.
        details_response = await client.get(
            f"/api/v1/rooms/{room_code}"
        )

        assert details_response.status_code == 200

        details = details_response.json()

        assert details["player_count"] == 1
        assert details["players"][0]["display_name"] == "Host Player"

        # Room details must not expose credentials.
        assert "session_token" not in str(details)
        assert "session_token_hash" not in str(details)

        # 3. Another player joins.
        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Second Player"},
        )

        assert join_response.status_code == 200

        joined_player = join_response.json()

        assert joined_player["player"]["display_name"] == "Second Player"
        assert joined_player["player"]["is_host"] is False
        assert joined_player["player_count"] == 2
        assert joined_player["session_token"]

        # Security: raw token is returned, hash is never exposed.
        assert "session_token" in joined_player
        assert "session_token_hash" not in str(joined_player)

        # 4. Verify that both players appear in room details.
        updated_details_response = await client.get(
            f"/api/v1/rooms/{room_code}"
        )

        assert updated_details_response.status_code == 200

        updated_details = updated_details_response.json()

        assert updated_details["player_count"] == 2

        # No credentials in room details.
        assert "session_token" not in str(updated_details)
        assert "session_token_hash" not in str(updated_details)

        player_names = [
            player["display_name"]
            for player in updated_details["players"]
        ]

        assert "Host Player" in player_names
        assert "Second Player" in player_names


@pytest.mark.asyncio
async def test_join_nonexistent_room_returns_404(api_client):
    async with api_client as client:
        response = await client.post(
            "/api/v1/rooms/NOPE99/join",
            json={"display_name": "Test Player"},
        )

        assert response.status_code == 404


@pytest.mark.asyncio
async def test_full_room_rejects_additional_player(api_client):
    async with api_client as client:

        # Create a room with capacity for only two players.
        create_response = await client.post(
            "/api/v1/rooms",
            json={
                "display_name": "Host Player",
                "max_players": 2,
            },
        )

        assert create_response.status_code == 201

        room_code = create_response.json()["room_code"]

        # Second player fills the room.
        second_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Second Player"},
        )

        assert second_response.status_code == 200

        # Third player must be rejected.
        third_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Third Player"},
        )

        assert third_response.status_code == 409
        assert third_response.json()["detail"] == "Room is full."