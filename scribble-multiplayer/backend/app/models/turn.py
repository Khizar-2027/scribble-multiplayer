
import uuid
import datetime

from sqlalchemy import (
    String,
    Integer,
    ForeignKey,
    DateTime,
    CheckConstraint,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Turn(Base):
    __tablename__ = "turns"

    __table_args__ = (
        UniqueConstraint(
            "game_id",
            "turn_number",
            name="uq_turn_game_number",
        ),
        CheckConstraint(
            "turn_number > 0",
            name="check_turn_number_positive",
        ),
        CheckConstraint(
            "status IN ('pending', 'in_progress', 'completed', 'skipped')",
            name="check_turn_status",
        ),
        CheckConstraint(
            "ends_at > started_at",
            name="check_turn_end_after_start",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    game_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("games.id", ondelete="RESTRICT"),
        nullable=False,
    )

    turn_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    drawer_game_player_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("game_players.id", ondelete="RESTRICT"),
        nullable=False,
    )

    secret_word: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
    )

    started_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    ends_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    ended_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    game: Mapped["Game"] = relationship(
        back_populates="turns",
    )

    drawer: Mapped["GamePlayer"] = relationship(
        back_populates="drawn_turns",
        foreign_keys=[drawer_game_player_id],
    )

    guesses: Mapped[list["Guess"]] = relationship(
        back_populates="turn",
    )

    score_events: Mapped[list["ScoreEvent"]] = relationship(
        back_populates="turn",
    )

