import uuid
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, Integer, String, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.room_membership import RoomMembership

class Room(Base):
    __tablename__ = "rooms"

    __table_args__ = (
        UniqueConstraint("code", name="uq_room_code"),
        UniqueConstraint("host_membership_id", name="uq_room_host_membership"),
        CheckConstraint(
            "max_players >= 2 AND max_players <= 8",
            name="check_room_max_players",
        ),
        CheckConstraint(
            "status IN ('waiting', 'in_game', 'closed')",
            name="check_room_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    code: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
    )

    host_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "room_memberships.id",
            ondelete="SET NULL",
            name="fk_rooms_host_membership_id",
            use_alter=True,
        ),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="waiting",
    )


    max_players: Mapped[int] = mapped_column(
        Integer,
        default=8,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    memberships: Mapped[list["RoomMembership"]] = relationship(
        back_populates="room",
        foreign_keys="[RoomMembership.room_id]",
    )

    host_membership: Mapped["RoomMembership | None"] = relationship(
        foreign_keys=[host_membership_id],
    )

    games: Mapped[list["Game"]] = relationship(
        back_populates="room",
    )
