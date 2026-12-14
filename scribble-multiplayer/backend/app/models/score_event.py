
import uuid
import datetime

from sqlalchemy import (
    String,
    Integer,
    ForeignKey,
    DateTime,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, relationships

from app.db.base import Base


class ScoreEvent(Base):
    __tablename__ = "score_events"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    game_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("games.id", ondelete="RESTRICT"),
        nullable=False,
    )

    turn_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("turns.id", ondelete="RESTRICT"),
        nullable=True,
    )

    game_player_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("game_players.id", ondelete="RESTRICT"),
        nullable=False,
    )

    points_delta: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    reason: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
    )

    game: Mapped["Game"] = relationship(
        back_populates="score_events",
    )

    game_player: Mapped["GamePlayer"] = relationship(
        back_populates="score_events",
    )

    turn: Mapped["Turn | None"] = relationship(
        back_populates="score_events",
    )
    