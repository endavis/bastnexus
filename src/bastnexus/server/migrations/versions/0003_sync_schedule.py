"""Remember when each store account was last tried, for the schedule."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("store_accounts", sa.Column("sync_tried_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("store_accounts", "sync_tried_at")
