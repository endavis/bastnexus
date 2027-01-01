"""Saving what a store account owns."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid7

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bastnexus.server.database import Lock, lock
from bastnexus.server.matching import match_new
from bastnexus.server.models import StoreAccount, StoreCopy, StoreGame
from bastnexus.server.stores import OwnedGame, StoreError


async def save_library(
    database: AsyncSession, account: StoreAccount, games: Sequence[OwnedGame]
) -> None:
    """Make the saved library of *account* match *games*, which must be complete.

    Raises ``StoreError`` without changing anything when every game is gone: a store that
    forgets a whole library is far more likely than someone who lost it. The caller commits.
    """
    # One sync at a time per account.
    this = StoreAccount.id == account.id
    if await database.scalar(select(StoreAccount.id).where(this).with_for_update()) is None:
        raise StoreError("The account was disconnected")
    now = datetime.now(UTC)
    mine = StoreCopy.account_id == account.id
    owned = mine & StoreCopy.removed_at.is_(None)
    if not games and await database.scalar(select(func.count()).where(owned)):
        raise StoreError("The store sent an empty library, so nothing was changed")
    if games:
        # Games are shared, so one sync at a time saves them.
        await lock(database, Lock.GAMES)
        add_game = insert(StoreGame)
        await database.execute(
            add_game.on_conflict_do_update(
                index_elements=["store", "store_id"],
                set_={"title": add_game.excluded.title},
                where=StoreGame.title != add_game.excluded.title,
            ),
            [
                {
                    "id": uuid7(),
                    "store": account.store,
                    "store_id": game.store_id,
                    "title": game.title,
                }
                for game in games
            ],
        )
        await match_new(database)
        found = await database.execute(
            select(StoreGame.store_id, StoreGame.id).where(
                StoreGame.store == account.store,
                StoreGame.store_id == func.any([game.store_id for game in games]),
            )
        )
        ids = {row.store_id: row.id for row in found}
        add_copy = insert(StoreCopy)
        await database.execute(
            add_copy.on_conflict_do_update(
                index_elements=["account_id", "game_id"],
                set_={
                    "minutes_played": func.coalesce(
                        add_copy.excluded.minutes_played, StoreCopy.minutes_played
                    ),
                    "last_played_at": func.coalesce(
                        add_copy.excluded.last_played_at, StoreCopy.last_played_at
                    ),
                    "removed_at": None,
                },
            ),
            [
                {
                    "account_id": account.id,
                    "game_id": ids[game.store_id],
                    "minutes_played": game.minutes_played,
                    "last_played_at": game.last_played_at,
                }
                for game in games
            ],
        )
        await database.execute(
            update(StoreCopy)
            .where(owned, StoreCopy.game_id != func.all(list(ids.values())))
            .values(removed_at=now)
            .execution_options(synchronize_session=False)
        )
    await database.execute(update(StoreAccount).where(this).values(synced_at=now))
