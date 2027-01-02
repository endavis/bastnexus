"""Add covers. Games are looked up again to learn which one they have."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "covers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("image_id", sa.String(), nullable=False),
        sa.Column("image", sa.LargeBinary()),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_covers")),
        sa.UniqueConstraint("image_id", name=op.f("uq_covers_image_id")),
    )
    op.add_column("igdb_games", sa.Column("cover", sa.String()))
    op.execute("UPDATE store_games SET igdb_tried_at = NULL")


def downgrade() -> None:
    op.drop_column("igdb_games", "cover")
    op.drop_table("covers")
