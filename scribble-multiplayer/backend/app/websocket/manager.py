
import asyncio
from collections import defaultdict
from typing import Any

from fastapi import WebSocket


class ConnectionManager:

    def __init__(self):
        self.connections = defaultdict(
            lambda: defaultdict(set)
        )
        self.lock = asyncio.Lock()

    async def connect(
        self,
        websocket: WebSocket,
        room_code: str,
        membership_id: str,
    ) -> bool:

        await websocket.accept()

        async with self.lock:
            player_connections = self.connections[room_code][membership_id]

            is_first_connection = not player_connections

            player_connections.add(websocket)

            return is_first_connection

    async def disconnect(
        self,
        websocket: WebSocket,
        room_code: str,
        membership_id: str,
    ) -> bool:

        async with self.lock:
            room_connections = self.connections.get(room_code)

            if room_connections is None:
                return False

            player_connections = room_connections.get(membership_id)

            if player_connections is None:
                return False

            player_connections.discard(websocket)

            is_final_connection = not player_connections

            if is_final_connection:
                del room_connections[membership_id]

            if not room_connections:
                del self.connections[room_code]

            return is_final_connection

    def get_room_connections(
        self,
        room_code: str,
    ) -> list[WebSocket]:

        room_connections = self.connections.get(room_code, {})

        return [
            websocket
            for player_connections in room_connections.values()
            for websocket in player_connections
        ]

    def _find_membership(
        self,
        room_code: str,
        websocket: WebSocket,
    ) -> str | None:

        room_connections = self.connections.get(room_code, {})

        for membership_id, player_connections in room_connections.items():
            if websocket in player_connections:
                return membership_id

        return None

    async def broadcast(
        self,
        room_code: str,
        message: dict[str, Any],
    ) -> list[str]:

        async with self.lock:
            room_connections = self.connections.get(room_code, {})

            connections_snapshot = [
                (membership_id, websocket)
                for membership_id, player_connections in room_connections.items()
                for websocket in player_connections
            ]

        failed_memberships = []

        for membership_id, websocket in connections_snapshot:
            try:
                await websocket.send_json(message)

            except Exception:
                final_connection = await self.disconnect(
                    websocket=websocket,
                    room_code=room_code,
                    membership_id=membership_id,
                )

                if final_connection:
                    failed_memberships.append(membership_id)

        return failed_memberships

    async def send_personal(
        self,
        room_code: str,
        membership_id: str,
        message: dict[str, Any],
    ):

        async with self.lock:
            room_connections = self.connections.get(room_code, {})

            player_connections = list(
                room_connections.get(membership_id, set())
            )

        final_connection_lost = False

        for websocket in player_connections:
            try:
                await websocket.send_json(message)

            except Exception:
                final_connection = await self.disconnect(
                    websocket=websocket,
                    room_code=room_code,
                    membership_id=membership_id,
                )

                if final_connection:
                    final_connection_lost = True

        return final_connection_lost
