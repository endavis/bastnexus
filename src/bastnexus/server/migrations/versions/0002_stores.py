"""Add stores, their games and the server's secrets."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "server_secrets",
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("value", sa.LargeBinary(), nullable=False),
        sa.PrimaryKeyConstraint("name", name=op.f("pk_server_secrets")),
    )
    op.create_table(
        "store_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("store", sa.String(20), nullable=False),
        sa.Column("external_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("is_private", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True)),
        sa.Column("sync_error", sa.String()),
        sa.CheckConstraint("store IN ('steam')", name=op.f("ck_store_accounts_store")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_store_accounts_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_store_accounts")),
        sa.UniqueConstraint("store", "external_id", name=op.f("uq_store_accounts_store")),
    )
    op.create_index(op.f("ix_store_accounts_user_id"), "store_accounts", ["user_id"])
    op.create_table(
        "store_games",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("store", sa.String(20), nullable=False),
        sa.Column("store_id", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.CheckConstraint("store IN ('steam')", name=op.f("ck_store_games_store")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_store_games")),
        sa.UniqueConstraint("store", "store_id", name=op.f("uq_store_games_store")),
    )
    op.create_table(
        "store_copies",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("game_id", sa.Uuid(), nullable=False),
        sa.Column("minutes_played", sa.Integer(), nullable=False),
        sa.Column("last_played_at", sa.DateTime(timezone=True)),
        sa.Column("removed_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["store_accounts.id"],
            name=op.f("fk_store_copies_account_id_store_accounts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["game_id"],
            ["store_games.id"],
            name=op.f("fk_store_copies_game_id_store_games"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("account_id", "game_id", name=op.f("pk_store_copies")),
    )
    op.create_index(op.f("ix_store_copies_game_id"), "store_copies", ["game_id"])


def downgrade() -> None:
    op.drop_table("store_copies")
    op.drop_table("store_games")
    op.drop_table("store_accounts")
    op.drop_table("server_secrets")
