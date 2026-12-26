from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.game import Game


async def has_unfinished_game_for_room(
    session: AsyncSession,
    room_id,
) -> bool:
    statement = select(Game.id).where(
        Game.room_id == room_id,
        Game.status.in_(["waiting", "in_progress"]),
    )

    result = await session.execute(statement)
    return result.scalar_one_or_none() is not None
