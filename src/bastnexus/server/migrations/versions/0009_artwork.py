"""Add pictures from the stores. The next syncs ask Epic for all items again, to learn theirs."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("store_games", sa.Column("artwork", sa.String()))
    op.add_column("store_games", sa.Column("artwork_tried_at", sa.DateTime(timezone=True)))
    op.add_column("epic_items", sa.Column("picture", sa.String()))
    op.execute("DELETE FROM epic_items")


def downgrade() -> None:
    op.drop_column("epic_items", "picture")
    op.drop_column("store_games", "artwork_tried_at")
    op.drop_column("store_games", "artwork")
    # Covers that no IGDB game has are removed by the server itself.
