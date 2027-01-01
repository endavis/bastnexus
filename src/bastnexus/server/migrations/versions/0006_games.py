"""Add games, which join what several stores sell. The server matches existing entries."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "games",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_games")),
    )
    op.add_column("store_games", sa.Column("game_id", sa.Uuid()))
    op.add_column("store_games", sa.Column("match_key", sa.String()))
    op.create_foreign_key(
        op.f("fk_store_games_game_id_games"), "store_games", "games", ["game_id"], ["id"]
    )
    op.create_index(op.f("ix_store_games_game_id"), "store_games", ["game_id"])
    op.create_index(op.f("ix_store_games_match_key"), "store_games", ["match_key"])


def downgrade() -> None:
    op.drop_column("store_games", "match_key")
    op.drop_column("store_games", "game_id")
    op.drop_table("games")
