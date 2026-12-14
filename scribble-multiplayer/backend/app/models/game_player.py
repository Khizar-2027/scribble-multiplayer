import uuid

from sqlalchemy import Integer, ForeignKey, String, UniqueConstraint, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

class GamePlayer(Base):
    __tablename__ = "game_players"
    __table_args__ = (
        UniqueConstraint(
            "game_id",
            "room_membership_id",
            name="uq_game_player_game_membership",
        ),
        CheckConstraint(
            "status IN ('active', 'left', 'disconnected')",
            name="check_game_player_status",
        ),
        CheckConstraint(
            "join_order > 0",
            name="check_game_player_join_order",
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

    room_membership_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("room_memberships.id", ondelete="RESTRICT"),
        nullable=False,
    )

    join_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )   

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="active",
    )

    game: Mapped["Game"] = relationship(
        back_populates="game_players",
    )

    room_membership: Mapped["RoomMembership"] = relationship(
        back_populates="game_players",
    )

    drawn_turns: Mapped[list["Turn"]] = relationship(
        back_populates="drawer",
        foreign_keys="Turn.drawer_game_player_id",
    )

    guesses: Mapped[list["Guess"]] = relationship(
        back_populates="game_player",
    )

    score_events: Mapped[list["ScoreEvent"]] = relationship(
        back_populates="game_player",
    )