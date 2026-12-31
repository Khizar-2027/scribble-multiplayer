
import asyncio
import secrets
import time
import uuid
from dataclasses import dataclass


TICKET_EXPIRY_SECONDS = 60


@dataclass
class TicketData:
    room_code: str
    membership_id: uuid.UUID
    expires_at: float


class WebSocketTicketManager:

    def __init__(self):
        self.tickets: dict[str, TicketData] = {}
        self.lock = asyncio.Lock()

    async def create_ticket(
        self,
        room_code: str,
        membership_id: uuid.UUID,
    ) -> str:

        ticket = secrets.token_urlsafe(32)

        ticket_data = TicketData(
            room_code=room_code,
            membership_id=membership_id,
            expires_at=time.monotonic() + TICKET_EXPIRY_SECONDS,
        )

        async with self.lock:
            self.tickets[ticket] = ticket_data

        return ticket

    async def consume_ticket(
        self,
        ticket: str,
        room_code: str,
    ) -> uuid.UUID | None:

        async with self.lock:
            ticket_data = self.tickets.pop(ticket, None)

            if ticket_data is None:
                return None

            if ticket_data.expires_at <= time.monotonic():
                return None

            if ticket_data.room_code != room_code:
                return None

            return ticket_data.membership_id


ticket_manager = WebSocketTicketManager()
