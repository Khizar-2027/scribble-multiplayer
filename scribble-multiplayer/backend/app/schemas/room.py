from pydantic import BaseModel, Field, field_validator
from typing import Literal
import uuid

from app.schemas.player import PlayerResponse

class HostTransferRequest(BaseModel):
    target_membership_id: uuid.UUID

class RoomCreateRequest(BaseModel):
    display_name: str = Field(min_length=2, max_length=20)
    max_players: int = Field(default=8, ge=2, le=8)

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str) -> str:
        value = value.strip()

        if not 2 <= len(value) <= 20:
            raise ValueError("Display name must be between 2 and 20 characters.")

        return value


class RoomJoinRequest(BaseModel):
    display_name: str = Field(min_length=2, max_length=20)

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str) -> str:
        value = value.strip()

        if not 2 <= len(value) <= 20:
            raise ValueError("Display name must be between 2 and 20 characters.")

        return value


class RoomCreateResponse(BaseModel):
    room_code: str
    room_status: Literal["waiting", "in_game", "closed"]
    host: PlayerResponse
    max_players: int
    player_count: int
    session_token: str


class RoomJoinResponse(BaseModel):
    room_code: str
    room_status: Literal["waiting", "in_game", "closed"]
    player: PlayerResponse
    player_count: int
    session_token: str


class RoomDetailsResponse(BaseModel):
    room_code: str
    status: Literal["waiting", "in_game", "closed"]
    max_players: int
    player_count: int
    players: list[PlayerResponse]

class RoomLeaveResponse(BaseModel):
    room_code: str
    membership_status: Literal["left"]
    host_reassigned: bool
    cleanup_eligible: bool

class WebSocketTicketResponse(BaseModel):
    ticket: str
    expires_in: int = 60