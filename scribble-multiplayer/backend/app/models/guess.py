
import uuid
import datetime

from sqlalchemy import (
    String,
    Integer,
    Boolean,
    ForeignKey,
    DateTime,
    CheckConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Guess(Base):
    __tablename__ = "guesses"

    __table_args__ = (
        CheckConstraint(
            "points_awarded >= 0",
            name="check_guess_points_non_negative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    turn_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("turns.id", ondelete="RESTRICT"),
        nullable=False,
    )

    game_player_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("game_players.id", ondelete="RESTRICT"),
        nullable=False,
    )

    guess_text: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    is_correct: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
    )

    points_awarded: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    submitted_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
    )

    turn: Mapped["Turn"] = relationship(
        back_populates="guesses",
    )

    game_player: Mapped["GamePlayer"] = relationship(
        back_populates="guesses",
    )

    