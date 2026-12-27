import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from app.main import app
from app.api.deps import get_db

from app.services.room_service import (
    disconnect_room_member,
)
from app.models.game import Game

from sqlalchemy import select

from app.models.room_membership import RoomMembership
from app.services.room_service import hash_session_token

from app.models.room import Room

@pytest.fixture
def test_session_factory(test_engine):
    return async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


@pytest.fixture
def api_client(test_session_factory):
    async def override_get_db():
        async with test_session_factory() as session:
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
        second_token = second_response.json()["session_token"]

        # Third player must initially be rejected.
        third_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Third Player"},
        )

        assert third_response.status_code == 409
        assert third_response.json()["detail"] == "Room is full."

        # Second player leaves the room.
        leave_response = await client.post(
            f"/api/v1/rooms/{room_code}/leave",
            headers={
                "Authorization": f"Bearer {second_token}"
            },
        )

        assert leave_response.status_code == 200
        assert leave_response.json()["membership_status"] == "left"

        # Third player retries after the slot becomes available.
        retry_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Third Player"},
        )

        assert retry_response.status_code == 200
        assert retry_response.json()["player_count"] == 2

        # Verify final room state.
        details_response = await client.get(
            f"/api/v1/rooms/{room_code}"
        )

        assert details_response.status_code == 200

        details = details_response.json()

        assert details["player_count"] == 2

        player_names = {
            player["display_name"]
            for player in details["players"]
        }

        assert player_names == {"Host Player", "Third Player"}



@pytest.mark.asyncio
async def test_player_can_leave_room(api_client):
    async with api_client as client:
        # Create room.
        create_response = await client.post(
            "/api/v1/rooms",
            json={
                "display_name": "Host Player",
                "max_players": 4,
            },
        )

        room = create_response.json()
        room_code = room["room_code"]

        # Join as another player.
        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Second Player"},
        )

        player_token = join_response.json()["session_token"]

        # Leave using the player's own credentials.
        leave_response = await client.post(
            f"/api/v1/rooms/{room_code}/leave",
            headers={"Authorization": f"Bearer {player_token}"},
        )

        assert leave_response.status_code == 200

        data = leave_response.json()

        assert data["room_code"] == room_code
        assert data["membership_status"] == "left"
        assert data["host_reassigned"] is False
        assert data["cleanup_eligible"] is False

        # Verify the player is no longer listed as active.
        details_response = await client.get(
            f"/api/v1/rooms/{room_code}"
        )

        details = details_response.json()

        assert details["player_count"] == 1
        assert all(
            player["display_name"] != "Second Player"
            for player in details["players"]
        )


@pytest.mark.asyncio
async def test_leave_requires_valid_credentials(api_client):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={
                "display_name": "Host Player",
                "max_players": 4,
            },
        )

        room_code = create_response.json()["room_code"]

        # Missing credentials.
        missing_response = await client.post(
            f"/api/v1/rooms/{room_code}/leave"
        )

        assert missing_response.status_code == 401

        # Invalid credentials.
        invalid_response = await client.post(
            f"/api/v1/rooms/{room_code}/leave",
            headers={"Authorization": "Bearer invalid-token"},
        )

        assert invalid_response.status_code == 401


@pytest.mark.asyncio
async def test_player_cannot_leave_another_room(api_client):
    async with api_client as client:
        # Create two separate rooms.
        first_room_response = await client.post(
            "/api/v1/rooms",
            json={
                "display_name": "First Host",
                "max_players": 4,
            },
        )

        second_room_response = await client.post(
            "/api/v1/rooms",
            json={
                "display_name": "Second Host",
                "max_players": 4,
            },
        )

        first_room_code = first_room_response.json()["room_code"]
        second_room_code = second_room_response.json()["room_code"]

        first_room_token = first_room_response.json()["session_token"]

        # Try using the first room's token in the second room.
        response = await client.post(
            f"/api/v1/rooms/{second_room_code}/leave",
            headers={
                "Authorization": f"Bearer {first_room_token}"
            },
        )

        assert response.status_code == 401


@pytest.mark.asyncio
async def test_leaving_updates_membership_status_and_left_at(
    api_client,
    test_session_factory,
):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={
                "display_name": "Host Player",
                "max_players": 4,
            },
        )

        room_code = create_response.json()["room_code"]

        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Second Player"},
        )

        player_token = join_response.json()["session_token"]
        token_hash = hash_session_token(player_token)

        leave_response = await client.post(
            f"/api/v1/rooms/{room_code}/leave",
            headers={"Authorization": f"Bearer {player_token}"},
        )

        assert leave_response.status_code == 200

        # Verify the actual database record.
        async with test_session_factory() as session:
            statement = select(RoomMembership).where(
                RoomMembership.session_token_hash == token_hash
            )

            result = await session.execute(statement)
            membership = result.scalar_one()

            assert membership.status == "left"
            assert membership.left_at is not None


@pytest.mark.asyncio
async def test_host_leaving_reassigns_host(api_client):
    async with api_client as client:
        # Create room.
        create_response = await client.post(
            "/api/v1/rooms",
            json={
                "display_name": "Original Host",
                "max_players": 4,
            },
        )

        room = create_response.json()
        room_code = room["room_code"]
        host_token = room["session_token"]

        # Another player joins.
        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Next Host"},
        )

        assert join_response.status_code == 200

        # Original host leaves.
        leave_response = await client.post(
            f"/api/v1/rooms/{room_code}/leave",
            headers={"Authorization": f"Bearer {host_token}"},
        )

        assert leave_response.status_code == 200
        assert leave_response.json()["host_reassigned"] is True

        # Verify the new host.
        details_response = await client.get(
            f"/api/v1/rooms/{room_code}"
        )

        details = details_response.json()

        next_host = next(
            player
            for player in details["players"]
            if player["display_name"] == "Next Host"
        )

        assert next_host["is_host"] is True


@pytest.mark.asyncio
async def test_already_left_player_cannot_leave_again(api_client):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={
                "display_name": "Host Player",
                "max_players": 4,
            },
        )

        room_code = create_response.json()["room_code"]

        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Second Player"},
        )

        token = join_response.json()["session_token"]
        headers = {"Authorization": f"Bearer {token}"}

        first_leave = await client.post(
            f"/api/v1/rooms/{room_code}/leave",
            headers=headers,
        )

        assert first_leave.status_code == 200

        second_leave = await client.post(
            f"/api/v1/rooms/{room_code}/leave",
            headers=headers,
        )

        # Authentication rejects memberships already marked as left.
        assert second_leave.status_code == 401


@pytest.mark.asyncio
async def test_disconnected_player_is_skipped_during_host_reassignment(
    api_client,
    test_session_factory,
):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={
                "display_name": "Original Host",
                "max_players": 4,
            },
        )

        room = create_response.json()
        room_code = room["room_code"]
        host_token = room["session_token"]

        # First candidate joins.
        first_join = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Disconnected Player"},
        )

        # Second candidate joins.
        second_join = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Connected Player"},
        )

        disconnected_hash = hash_session_token(
            first_join.json()["session_token"]
        )

        # Simulate an unexpected disconnection.
        async with test_session_factory() as session:
            result = await session.execute(
                select(RoomMembership).where(
                    RoomMembership.session_token_hash == disconnected_hash
                )
            )

            membership = result.scalar_one()
            membership.status = "disconnected"
            await session.commit()

        # Original host leaves.
        leave_response = await client.post(
            f"/api/v1/rooms/{room_code}/leave",
            headers={"Authorization": f"Bearer {host_token}"},
        )

        assert leave_response.status_code == 200
        assert leave_response.json()["host_reassigned"] is True

        details_response = await client.get(
            f"/api/v1/rooms/{room_code}"
        )

        details = details_response.json()

        new_host = next(
            player
            for player in details["players"]
            if player["display_name"] == "Connected Player"
        )

        assert new_host["is_host"] is True


@pytest.mark.asyncio
async def test_host_becomes_none_when_no_connected_replacement_exists(
    api_client,
    test_session_factory,
):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={
                "display_name": "Original Host",
                "max_players": 4,
            },
        )

        room = create_response.json()
        room_code = room["room_code"]
        host_token = room["session_token"]

        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "Disconnected Player"},
        )

        disconnected_hash = hash_session_token(
            join_response.json()["session_token"]
        )

        # Simulate the only other player disconnecting.
        async with test_session_factory() as session:
            result = await session.execute(
                select(RoomMembership).where(
                    RoomMembership.session_token_hash == disconnected_hash
                )
            )

            membership = result.scalar_one()
            membership.status = "disconnected"
            await session.commit()

        leave_response = await client.post(
            f"/api/v1/rooms/{room_code}/leave",
            headers={"Authorization": f"Bearer {host_token}"},
        )

        assert leave_response.status_code == 200
        assert leave_response.json()["host_reassigned"] is False

        # Verify the actual room host reference.
        async with test_session_factory() as session:
            result = await session.execute(
                select(Room).where(Room.code == room_code)
            )

            database_room = result.scalar_one()

            assert database_room.host_membership_id is None


@pytest.mark.asyncio
async def test_host_can_transfer_ownership(api_client):
    async with api_client as client:
        # Create room as the first player (host).
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "HostPlayer"},
        )
        assert create_response.status_code == 201

        room_data = create_response.json()
        room_code = room_data["room_code"]
        host_token = room_data["session_token"]

        # Join as the second player.
        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "SecondPlayer"},
        )
        assert join_response.status_code == 200

        second_player = join_response.json()
        second_token = second_player["session_token"]
        second_membership_id = second_player["player"]["membership_id"]

        # Transfer host ownership.
        transfer_response = await client.patch(
            f"/api/v1/rooms/{room_code}/host",
            json={"target_membership_id": second_membership_id},
            headers={"Authorization": f"Bearer {host_token}"},
        )

        assert transfer_response.status_code == 200

        # Verify the room now identifies the second player as host.
        details_response = await client.get(
            f"/api/v1/rooms/{room_code}"
        )
        assert details_response.status_code == 200

        players = details_response.json()["players"]

        new_host = next(
            player for player in players
            if player["membership_id"] == second_membership_id
        )

        assert new_host["is_host"] is True

        old_host = next(
            player for player in players
            if player["display_name"] == "HostPlayer"
        )

        assert old_host["is_host"] is False

@pytest.mark.asyncio
async def test_non_host_cannot_transfer_ownership(api_client):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "HostPlayer"},
        )
        room_data = create_response.json()
        room_code = room_data["room_code"]
        host_token = room_data["session_token"]

        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "SecondPlayer"},
        )
        join_data = join_response.json()
        second_token = join_data["session_token"]

        response = await client.patch(
            f"/api/v1/rooms/{room_code}/host",
            json={
                "target_membership_id": create_response.json()["host"]["membership_id"]
            },
            headers={"Authorization": f"Bearer {second_token}"},
        )

        assert response.status_code == 403

@pytest.mark.asyncio
async def test_host_cannot_transfer_to_player_from_another_room(api_client):
    async with api_client as client:
        # Create the first room.
        first_room_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "FirstHost"},
        )
        first_room = first_room_response.json()

        # Create a separate room.
        second_room_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "OtherHost"},
        )
        second_room = second_room_response.json()

        # Attempt to make the second room's host the first room's host.
        response = await client.patch(
            f"/api/v1/rooms/{first_room['room_code']}/host",
            json={
                "target_membership_id": (
                    second_room["host"]["membership_id"]
                )
            },
            headers={
                "Authorization": f"Bearer {first_room['session_token']}"
            },
        )

        assert response.status_code == 409


@pytest.mark.asyncio
async def test_left_player_cannot_become_host(api_client):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "HostPlayer"},
        )
        room = create_response.json()
        room_code = room["room_code"]
        host_token = room["session_token"]

        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "LeavingPlayer"},
        )
        player = join_response.json()

        leave_response = await client.post(
            f"/api/v1/rooms/{room_code}/leave",
            headers={
                "Authorization": f"Bearer {player['session_token']}"
            },
        )
        assert leave_response.status_code == 200

        response = await client.patch(
            f"/api/v1/rooms/{room_code}/host",
            json={
                "target_membership_id": player["player"]["membership_id"]
            },
            headers={"Authorization": f"Bearer {host_token}"},
        )

        assert response.status_code == 409


@pytest.mark.asyncio
async def test_disconnected_player_cannot_become_host(
    api_client,
    test_session_factory,
):
    from sqlalchemy import update
    from app.models.room_membership import RoomMembership

    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "HostPlayer"},
        )
        room = create_response.json()
        room_code = room["room_code"]

        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "DisconnectedPlayer"},
        )
        player = join_response.json()

        async with test_session_factory() as session:
            await session.execute(
                update(RoomMembership)
                .where(
                    RoomMembership.id
                    == player["player"]["membership_id"]
                )
                .values(status="disconnected")
            )
            await session.commit()

        response = await client.patch(
            f"/api/v1/rooms/{room_code}/host",
            json={
                "target_membership_id": player["player"]["membership_id"]
            },
            headers={
                "Authorization": f"Bearer {room['session_token']}"
            },
        )

        assert response.status_code == 409


@pytest.mark.asyncio
async def test_host_cannot_transfer_ownership_to_self(api_client):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "HostPlayer"},
        )
        room = create_response.json()

        response = await client.patch(
            f"/api/v1/rooms/{room['room_code']}/host",
            json={
                "target_membership_id": room["host"]["membership_id"]
            },
            headers={
                "Authorization": f"Bearer {room['session_token']}"
            },
        )

        assert response.status_code == 409


@pytest.mark.asyncio
async def test_old_host_cannot_transfer_after_ownership_changes(
    api_client,
):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "OldHost"},
        )
        room = create_response.json()
        room_code = room["room_code"]

        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "NewHost"},
        )
        player = join_response.json()

        transfer_response = await client.patch(
            f"/api/v1/rooms/{room_code}/host",
            json={
                "target_membership_id": player["player"]["membership_id"]
            },
            headers={
                "Authorization": f"Bearer {room['session_token']}"
            },
        )
        assert transfer_response.status_code == 200

        # Old host attempts another transfer.
        second_transfer = await client.patch(
            f"/api/v1/rooms/{room_code}/host",
            json={
                "target_membership_id": room["host"]["membership_id"]
            },
            headers={
                "Authorization": f"Bearer {room['session_token']}"
            },
        )

        assert second_transfer.status_code == 403


@pytest.mark.asyncio
async def test_new_host_can_transfer_ownership_again(api_client):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "FirstHost"},
        )
        room = create_response.json()
        room_code = room["room_code"]

        second_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "SecondPlayer"},
        )
        second = second_response.json()

        third_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "ThirdPlayer"},
        )
        third = third_response.json()

        # First host transfers to second player.
        first_transfer = await client.patch(
            f"/api/v1/rooms/{room_code}/host",
            json={
                "target_membership_id": second["player"]["membership_id"]
            },
            headers={
                "Authorization": f"Bearer {room['session_token']}"
            },
        )
        assert first_transfer.status_code == 200

        # Second player transfers to third player.
        second_transfer = await client.patch(
            f"/api/v1/rooms/{room_code}/host",
            json={
                "target_membership_id": third["player"]["membership_id"]
            },
            headers={
                "Authorization": f"Bearer {second['session_token']}"
            },
        )

        assert second_transfer.status_code == 200


@pytest.mark.asyncio
async def test_host_transfer_requires_authentication(api_client):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "HostPlayer"},
        )
        room = create_response.json()

        response = await client.patch(
            f"/api/v1/rooms/{room['room_code']}/host",
            json={
                "target_membership_id": room["host"]["membership_id"]
            },
        )

        assert response.status_code == 401


@pytest.mark.asyncio
async def test_host_transfer_response_does_not_expose_tokens(
    api_client,
):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "HostPlayer"},
        )
        room = create_response.json()
        room_code = room["room_code"]

        join_response = await client.post(
            f"/api/v1/rooms/{room_code}/join",
            json={"display_name": "SecondPlayer"},
        )
        player = join_response.json()

        response = await client.patch(
            f"/api/v1/rooms/{room_code}/host",
            json={
                "target_membership_id": player["player"]["membership_id"]
            },
            headers={
                "Authorization": f"Bearer {room['session_token']}"
            },
        )

        assert response.status_code == 200

        response_text = response.text.lower()

        assert "session_token" not in response_text
        assert "session_token_hash" not in response_text
        assert room["session_token"] not in response.text
        assert player["session_token"] not in response.text


@pytest.mark.asyncio
async def test_disconnect_marks_player_disconnected(
    api_client,
    test_session_factory,
):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "HostPlayer"},
        )
        room = create_response.json()

        join_response = await client.post(
            f"/api/v1/rooms/{room['room_code']}/join",
            json={"display_name": "SecondPlayer"},
        )
        player = join_response.json()

        async with test_session_factory() as session:
            await disconnect_room_member(
                session=session,
                room_code=room["room_code"],
                membership_id=player["player"]["membership_id"],
            )

        details = await client.get(
            f"/api/v1/rooms/{room['room_code']}"
        )

        disconnected_player = next(
            p for p in details.json()["players"]
            if p["membership_id"] == player["player"]["membership_id"]
        )

        assert disconnected_player["status"] == "disconnected"


@pytest.mark.asyncio
async def test_disconnect_does_not_remove_host_ownership(
    api_client,
    test_session_factory,
):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "HostPlayer"},
        )
        room = create_response.json()

        async with test_session_factory() as session:
            await disconnect_room_member(
                session=session,
                room_code=room["room_code"],
                membership_id=room["host"]["membership_id"],
            )

        details = await client.get(
            f"/api/v1/rooms/{room['room_code']}"
        )

        host = next(
            p for p in details.json()["players"]
            if p["membership_id"] == room["host"]["membership_id"]
        )

        assert host["status"] == "disconnected"
        assert host["is_host"] is True


@pytest.mark.asyncio
async def test_reconnect_restores_disconnected_player(api_client):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "HostPlayer"},
        )
        room = create_response.json()

        join_response = await client.post(
            f"/api/v1/rooms/{room['room_code']}/join",
            json={"display_name": "SecondPlayer"},
        )
        player = join_response.json()

        # Simulate unexpected disconnection.
        from app.services.room_service import disconnect_room_member

        # Use the existing test database session factory through the fixture.
        # This test's disconnect setup is performed in the next test below.


@pytest.mark.asyncio
async def test_reconnect_restores_disconnected_player(
    api_client,
    test_session_factory,
):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "HostPlayer"},
        )
        room = create_response.json()

        join_response = await client.post(
            f"/api/v1/rooms/{room['room_code']}/join",
            json={"display_name": "SecondPlayer"},
        )
        player = join_response.json()

        async with test_session_factory() as session:
            await disconnect_room_member(
                session=session,
                room_code=room["room_code"],
                membership_id=player["player"]["membership_id"],
            )

        reconnect_response = await client.post(
            f"/api/v1/rooms/{room['room_code']}/reconnect",
            headers={
                "Authorization": f"Bearer {player['session_token']}"
            },
        )

        assert reconnect_response.status_code == 200

        reconnected_player = next(
            p for p in reconnect_response.json()["players"]
            if p["membership_id"] == player["player"]["membership_id"]
        )

        assert reconnected_player["status"] == "connected"


@pytest.mark.asyncio
async def test_player_who_left_cannot_reconnect(api_client):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "HostPlayer"},
        )
        room = create_response.json()

        join_response = await client.post(
            f"/api/v1/rooms/{room['room_code']}/join",
            json={"display_name": "SecondPlayer"},
        )
        player = join_response.json()

        leave_response = await client.post(
            f"/api/v1/rooms/{room['room_code']}/leave",
            headers={
                "Authorization": f"Bearer {player['session_token']}"
            },
        )
        assert leave_response.status_code == 200

        reconnect_response = await client.post(
            f"/api/v1/rooms/{room['room_code']}/reconnect",
            headers={
                "Authorization": f"Bearer {player['session_token']}"
            },
        )

        assert reconnect_response.status_code == 401


@pytest.mark.asyncio
async def test_disconnect_does_not_change_left_membership(
    api_client,
    test_session_factory,
):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "HostPlayer"},
        )
        room = create_response.json()

        join_response = await client.post(
            f"/api/v1/rooms/{room['room_code']}/join",
            json={"display_name": "SecondPlayer"},
        )
        player = join_response.json()

        await client.post(
            f"/api/v1/rooms/{room['room_code']}/leave",
            headers={
                "Authorization": f"Bearer {player['session_token']}"
            },
        )

        async with test_session_factory() as session:
            await disconnect_room_member(
                session=session,
                room_code=room["room_code"],
                membership_id=player["player"]["membership_id"],
            )

        details = await client.get(
            f"/api/v1/rooms/{room['room_code']}"
        )

        # Left memberships are excluded from room details.
        assert all(
            p["membership_id"] != player["player"]["membership_id"]
            for p in details.json()["players"]
        )


@pytest.mark.asyncio
async def test_last_player_leaving_without_game_is_cleanup_eligible(api_client):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "OnlyPlayer"},
        )
        room = create_response.json()

        response = await client.post(
            f"/api/v1/rooms/{room['room_code']}/leave",
            headers={
                "Authorization": f"Bearer {room['session_token']}"
            },
        )

        assert response.status_code == 200
        assert response.json()["cleanup_eligible"] is True


@pytest.mark.asyncio
async def test_last_player_leaving_with_unfinished_game_is_not_cleanup_eligible(
    api_client,
    test_session_factory,
):
    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "OnlyPlayer"},
        )
        room = create_response.json()

        async with test_session_factory() as session:
            session.add(
                Game(
                    room_id=room["host"]["membership_id"],
                    status="waiting",
                    total_turns=0,
                    turn_duration_seconds=60,
                )
            )
            await session.commit()


@pytest.mark.asyncio
async def test_last_player_leaving_with_unfinished_game_is_not_cleanup_eligible(
    api_client,
    test_session_factory,
):
    from sqlalchemy import select
    from app.models.room import Room

    async with api_client as client:
        create_response = await client.post(
            "/api/v1/rooms",
            json={"display_name": "OnlyPlayer"},
        )
        room_data = create_response.json()
        room_code = room_data["room_code"]

        async with test_session_factory() as session:
            result = await session.execute(
                select(Room).where(Room.code == room_code)
            )
            room = result.scalar_one()

            session.add(
                Game(
                    room_id=room.id,
                    status="waiting",
                    total_turns=0,
                    turn_duration_seconds=60,
                )
            )
            await session.commit()

        leave_response = await client.post(
            f"/api/v1/rooms/{room_code}/leave",
            headers={
                "Authorization": f"Bearer {room_data['session_token']}"
            },
        )

        assert leave_response.status_code == 200
        assert leave_response.json()["cleanup_eligible"] is False
