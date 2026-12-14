
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, ForeignKey, DateTime, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class RoomMembership(Base):
    __tablename__ = "room_memberships"

    __table_args__ = (
        CheckConstraint(
            "status IN ('connected', 'disconnected', 'left')",
            name="check_room_membership_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    room_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("rooms.id", ondelete="RESTRICT"),
        nullable=False,
    )

    display_name: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    session_token_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="connected",
    )

    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    disconnected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    left_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    room: Mapped["Room"] = relationship(
        back_populates="memberships",
        foreign_keys=[room_id],
    )

    game_players: Mapped[list["GamePlayer"]] = relationship(
        back_populates="room_membership",
    )