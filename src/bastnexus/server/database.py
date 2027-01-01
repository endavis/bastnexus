"""Connecting to the database and bringing its tables up to date."""

from __future__ import annotations

from collections.abc import AsyncIterator
from enum import IntEnum
from pathlib import Path
from typing import Annotated

from alembic import command
from alembic.config import Config
from fastapi import Depends, HTTPException, Request
from sqlalchemy import Connection, func, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

MIGRATIONS = Path(__file__).parent / "migrations"


class Lock(IntEnum):
    """PostgreSQL advisory locks. The numbers only need to differ from each other."""

    MIGRATE = 7_301_001
    ACCOUNTS = 7_301_002
    GAMES = 7_301_003


async def lock(connection: AsyncConnection | AsyncSession, which: Lock) -> None:
    """Wait for *which*, and hold it until the transaction ends."""
    await connection.execute(select(func.pg_advisory_xact_lock(which.value)))


def _upgrade(connection: Connection) -> None:
    config = Config()
    # Config reads "%" as the start of a placeholder.
    config.set_main_option("script_location", str(MIGRATIONS).replace("%", "%%"))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


async def migrate(engine: AsyncEngine) -> None:
    """Apply the missing migrations: all of them, or none if one fails."""
    async with engine.begin() as connection:
        await lock(connection, Lock.MIGRATE)
        await connection.run_sync(_upgrade)


async def _open(request: Request) -> AsyncIterator[AsyncSession]:
    if not request.app.state.ready:
        raise HTTPException(503, "The database is not ready")
    async with AsyncSession(request.app.state.engine, expire_on_commit=False) as session:
        yield session


Database = Annotated[AsyncSession, Depends(_open)]
"""A database session for one request. Changes need an explicit commit."""
