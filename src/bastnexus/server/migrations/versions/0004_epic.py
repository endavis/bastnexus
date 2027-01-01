"""Add Epic: its sign-ins, its catalog, and games with unknown playtime."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def _allow_stores(condition: str) -> None:
    for table in ("store_accounts", "store_games"):
        name = op.f(f"ck_{table}_store")
        op.drop_constraint(name, table)
        op.create_check_constraint(name, table, condition)


def upgrade() -> None:
    _allow_stores("store IN ('steam', 'epic')")
    op.add_column("store_accounts", sa.Column("credentials", sa.LargeBinary()))
    op.alter_column("store_copies", "minutes_played", nullable=True)
    op.create_table(
        "epic_items",
        sa.Column("namespace", sa.String(), nullable=False),
        sa.Column("item_id", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("is_game", sa.Boolean(), nullable=False),
        sa.Column("windows_app", sa.String()),
        sa.PrimaryKeyConstraint("namespace", "item_id", name=op.f("pk_epic_items")),
    )


def downgrade() -> None:
    op.drop_table("epic_items")
    op.execute("DELETE FROM store_accounts WHERE store = 'epic'")
    op.execute("DELETE FROM store_games WHERE store = 'epic'")
    op.execute("UPDATE store_copies SET minutes_played = 0 WHERE minutes_played IS NULL")
    op.alter_column("store_copies", "minutes_played", nullable=False)
    op.drop_column("store_accounts", "credentials")
    _allow_stores("store IN ('steam')")
