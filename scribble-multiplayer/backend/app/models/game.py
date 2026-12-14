import uuid
import datetime

from sqlalchemy import Integer, String, ForeignKey, DateTime, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

class Game(Base):
    __tablename__ = "games"

    __table_args__ = (
        CheckConstraint(
            "status IN ('waiting', 'in_progress', 'completed')",
            name="check_game_status",
        ),
        CheckConstraint(
            "total_turns >= 0",
            name="check_game_total_turns",
        ),
        CheckConstraint(
            "turn_duration_seconds > 0",
            name="check_game_turn_duration",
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

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="waiting",
    )

    total_turns: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    turn_duration_seconds: Mapped[int] = mapped_column(
        Integer,
        default=60,
        nullable=False,
    )

    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc)
    )

    started_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True),    
        nullable=True,
    )

    finished_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )   

    room: Mapped["Room"] = relationship(
        back_populates="games", 
    )

    game_players: Mapped[list["GamePlayer"]] = relationship(
        back_populates="game",
    )

    turns: Mapped[list["Turn"]] = relationship(
        back_populates="game",
    )

    score_events: Mapped[list["ScoreEvent"]] = relationship(
        back_populates="game",
    )

    