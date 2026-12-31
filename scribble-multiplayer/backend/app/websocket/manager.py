from collections import defaultdict
from typing import Any
from fastapi import WebSocket

class ConnectionManager:

    def __init__(self):
        self.connections = defaultdict(
            lambda: defaultdict(set)
        )

    async def connect(
            self,
            websocket: WebSocket,
            room_code: str,
            membership_id: str,
    ):
        await websocket.accept()

        self.connections[room_code][membership_id].add(websocket)

    async def disconnect(
        self,
        websocket: WebSocket,
        room_code: str,
        membership_id: str,
    ):
        room_connections = self.connections.get(room_code)

        if room_connections is None:
            return

        player_connections = room_connections.get(membership_id)

        if player_connections is None:
            return

        player_connections.discard(websocket)

        if not player_connections:
            del room_connections[membership_id]

        if not room_connections:
            del self.connections[room_code]


    def get_room_connections(self, room_code: str) -> list[WebSocket]:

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

        room_credential = self.connections.get(room_code, {})

        for membership_id, player_connections in room_credential.items():
            if websocket in player_connections:
                return membership_id

        return None

    async def broadcast(
            self,
            room_code: str,
            message: dict[str, Any]
    ):
        connections = self.get_room_connections(room_code)

        failed_connections = []
        
        for websocket in connections:
            try:
                await websocket.send_json(message)
            except Exception:
                failed_connections.append(websocket)

        for websocket in failed_connections:

            membership_id = self._find_membership(
                room_code=room_code,
                websocket=websocket,
            )

            if membership_id is not None:
                await self.disconnect(
                    websocket=websocket,
                    room_code=room_code,
                    membership_id=membership_id
                )


    async def send_personal(
            self,
            room_code: str,
            membership_id: str,
            message: dict[str, Any],
    ):
        room_connections = self.connections.get(room_code, {})
        
        player_connections = room_connections.get(membership_id, set())

        failed_connections = []

        for websocket in player_connections:
            try:
                await websocket.send_json(message)
            except Exception:
                failed_connections.append(websocket)

        for websocket in failed_connections:
            await self.disconnect(
                websocket=websocket,
                room_code=room_code,
                membership_id=membership_id
            )