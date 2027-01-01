"""Finding out which games from different stores are the same one."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from uuid import UUID, uuid7

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bastnexus.server.database import Lock, lock
from bastnexus.server.models import Game, Store, StoreGame

_ACCENTS = re.compile("[\u0300-\u036f]")  # not the marks that change letters in other scripts


def match_key(title: str) -> str:
    """Reduce *title* to what has to be the same: its letters and digits.

    Words such as "Remastered" are kept, because they often mean another game.
    """
    plain = re.sub("[™®©℠]", "", title).replace("&", " and ")
    plain = _ACCENTS.sub("", unicodedata.normalize("NFKD", plain))
    plain = unicodedata.normalize("NFC", plain).casefold()
    return "".join(character for character in plain if character.isalnum())


async def match_new(database: AsyncSession) -> None:
    """Give every new store game its game: one that is there already, or a new one.

    Never looks at a store game again, so changes by hand stay. The caller commits.
    """
    await lock(database, Lock.GAMES)
    unmatched = StoreGame.game_id.is_(None)
    new = (
        await database.scalars(
            select(StoreGame).where(unmatched).order_by(StoreGame.store, StoreGame.id)
        )
    ).all()
    if not new:
        return
    keys = {entry.id: match_key(entry.title) for entry in new}
    same_store = Counter((entry.store, keys[entry.id]) for entry in new)

    known = select(StoreGame.game_id).where(StoreGame.match_key == func.any(list(keys.values())))
    games: defaultdict[str, set[UUID]] = defaultdict(set)
    stores: defaultdict[UUID, set[Store]] = defaultdict(set)
    for entry in await database.scalars(select(StoreGame).where(StoreGame.game_id.in_(known))):
        if entry.game_id and entry.match_key is not None:
            games[entry.match_key].add(entry.game_id)
            stores[entry.game_id].add(entry.store)

    created, matched = [], []
    for entry in new:
        key = keys[entry.id]
        candidates = games[key]
        game_id = next(iter(candidates), None)
        # In doubt, they stay apart: joining by hand is easier than noticing a wrong match.
        if (
            not key
            or game_id is None
            or len(candidates) > 1
            or entry.store in stores[game_id]
            or same_store[entry.store, key] > 1
        ):
            game_id = uuid7()
            created.append({"id": game_id})
        games[key].add(game_id)
        stores[game_id].add(entry.store)
        matched.append({"id": entry.id, "game_id": game_id, "match_key": key})
    if created:
        await database.execute(insert(Game), created)
    await database.execute(update(StoreGame), matched)


async def join(database: AsyncSession, game_id: UUID, other_id: UUID) -> bool:
    """Make two games one. Returns whether both exist. The caller commits."""
    await lock(database, Lock.GAMES)
    found = await database.scalars(select(Game.id).where(Game.id.in_([game_id, other_id])))
    if len(found.all()) != 2:
        return False
    await database.execute(
        update(StoreGame)
        .where(StoreGame.game_id.in_([game_id, other_id]))
        .values(game_id=game_id, separated=False)
    )
    await database.execute(delete(Game).where(Game.id == other_id))
    return True


async def join_same(database: AsyncSession) -> None:
    """Join games from different stores that are the same one in IGDB. The caller commits.

    Leaves alone what an admin separated, and never puts two entries of one store together.
    """
    await lock(database, Lock.GAMES)
    rows = await database.execute(
        select(Game.id, StoreGame.store, StoreGame.igdb_id, StoreGame.separated)
        .join(StoreGame, StoreGame.game_id == Game.id)
        .order_by(StoreGame.id)
    )
    stores: defaultdict[UUID, list[Store]] = defaultdict(list)
    same: defaultdict[int, list[UUID]] = defaultdict(list)
    for game_id, store, igdb_id, separated in rows:
        stores[game_id].append(store)
        if igdb_id is not None and not separated and game_id not in same[igdb_id]:
            same[igdb_id].append(game_id)
    moved: dict[UUID, UUID] = {}
    """Where games went that were joined with another."""
    for found in same.values():
        game_ids = list(dict.fromkeys(moved.get(game_id, game_id) for game_id in found))
        together = [store for game_id in game_ids for store in stores[game_id]]
        if len(game_ids) < 2 or len(together) > len(set(together)):
            continue
        first, *others = game_ids
        await database.execute(
            update(StoreGame).where(StoreGame.game_id.in_(others)).values(game_id=first)
        )
        await database.execute(delete(Game).where(Game.id.in_(others)))
        stores[first] = together
        moved = {old: first if new in others else new for old, new in moved.items()}
        moved |= dict.fromkeys(others, first)


async def separate(database: AsyncSession, store_game_id: UUID) -> bool:
    """Make one store's version a game of its own. Returns whether it exists."""
    await lock(database, Lock.GAMES)
    entry = await database.get(StoreGame, store_game_id)
    if entry is None:
        return False
    together = await database.scalar(select(func.count()).where(StoreGame.game_id == entry.game_id))
    if together and together > 1:
        game = Game(id=uuid7())
        database.add(game)
        await database.flush()
        entry.game_id = game.id
        entry.separated = True
    return True
