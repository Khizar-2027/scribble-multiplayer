
import asyncio
import uuid

import pytest

from app.websocket.ticket import WebSocketTicketManager


@pytest.fixture
def ticket_manager():
    return WebSocketTicketManager()


@pytest.mark.asyncio
async def test_create_ticket(ticket_manager):
    membership_id = uuid.uuid4()

    ticket = await ticket_manager.create_ticket(
        room_code="ABC123",
        membership_id=membership_id,
    )

    assert isinstance(ticket, str)
    assert len(ticket) > 20
    assert ticket in ticket_manager.tickets


@pytest.mark.asyncio
async def test_consume_valid_ticket(ticket_manager):
    membership_id = uuid.uuid4()

    ticket = await ticket_manager.create_ticket(
        room_code="ABC123",
        membership_id=membership_id,
    )

    result = await ticket_manager.consume_ticket(
        ticket=ticket,
        room_code="ABC123",
    )

    assert result == membership_id


@pytest.mark.asyncio
async def test_ticket_cannot_be_reused(ticket_manager):
    membership_id = uuid.uuid4()

    ticket = await ticket_manager.create_ticket(
        room_code="ABC123",
        membership_id=membership_id,
    )

    first_result = await ticket_manager.consume_ticket(
        ticket,
        "ABC123",
    )

    second_result = await ticket_manager.consume_ticket(
        ticket,
        "ABC123",
    )

    assert first_result == membership_id
    assert second_result is None


@pytest.mark.asyncio
async def test_expired_ticket_is_rejected(ticket_manager):
    membership_id = uuid.uuid4()

    ticket = await ticket_manager.create_ticket(
        "ABC123",
        membership_id,
    )

    ticket_manager.tickets[ticket].expires_at = 0

    result = await ticket_manager.consume_ticket(
        ticket,
        "ABC123",
    )

    assert result is None


@pytest.mark.asyncio
async def test_wrong_room_is_rejected(ticket_manager):
    membership_id = uuid.uuid4()

    ticket = await ticket_manager.create_ticket(
        "ABC123",
        membership_id,
    )

    result = await ticket_manager.consume_ticket(
        ticket,
        "XYZ789",
    )

    assert result is None


@pytest.mark.asyncio
async def test_invalid_ticket_is_rejected(ticket_manager):
    result = await ticket_manager.consume_ticket(
        "invalid-ticket",
        "ABC123",
    )

    assert result is None


@pytest.mark.asyncio
async def test_simultaneous_consumption_only_succeeds_once(ticket_manager):
    membership_id = uuid.uuid4()

    ticket = await ticket_manager.create_ticket(
        "ABC123",
        membership_id,
    )

    results = await asyncio.gather(
        ticket_manager.consume_ticket(ticket, "ABC123"),
        ticket_manager.consume_ticket(ticket, "ABC123"),
    )

    assert results.count(membership_id) == 1
    assert results.count(None) == 1
