"""add missing game room foreign key

Revision ID: 565c78630daa
Revises: 64ad38d03e55
Create Date: 2026-12-14 16:21:13.982708

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '565c78630daa'
down_revision: Union[str, Sequence[str], None] = '64ad38d03e55'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_foreign_key(
        'fk_games_room_id_rooms',
        'games',
        'rooms',
        ['room_id'],
        ['id'],
        ondelete='RESTRICT',
    )


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_constraint(
        'fk_games_room_id_rooms',
        'games',
        type_='foreignkey',
    )
