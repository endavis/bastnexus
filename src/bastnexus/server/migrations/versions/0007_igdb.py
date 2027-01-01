"""Add what IGDB says about games."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "igdb_games",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("summary", sa.String(), nullable=False),
        sa.Column("released", sa.Date()),
        sa.Column("genres", postgresql.ARRAY(sa.String()), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_igdb_games")),
    )
    op.add_column("store_games", sa.Column("igdb_id", sa.Integer()))
    op.add_column("store_games", sa.Column("igdb_tried_at", sa.DateTime(timezone=True)))
    op.add_column(
        "store_games",
        sa.Column("separated", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_foreign_key(
        op.f("fk_store_games_igdb_id_igdb_games"), "store_games", "igdb_games", ["igdb_id"], ["id"]
    )
    op.create_index(op.f("ix_store_games_igdb_id"), "store_games", ["igdb_id"])


def downgrade() -> None:
    op.drop_column("store_games", "separated")
    op.drop_column("store_games", "igdb_tried_at")
    op.drop_column("store_games", "igdb_id")
    op.drop_table("igdb_games")
