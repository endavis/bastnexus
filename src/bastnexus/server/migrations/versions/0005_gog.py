"""Allow GOG as a store."""

from __future__ import annotations

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _allow_stores(condition: str) -> None:
    for table in ("store_accounts", "store_games"):
        name = op.f(f"ck_{table}_store")
        op.drop_constraint(name, table)
        op.create_check_constraint(name, table, condition)


def upgrade() -> None:
    _allow_stores("store IN ('steam', 'epic', 'gog')")


def downgrade() -> None:
    op.execute("DELETE FROM store_accounts WHERE store = 'gog'")
    op.execute("DELETE FROM store_games WHERE store = 'gog'")
    _allow_stores("store IN ('steam', 'epic')")
