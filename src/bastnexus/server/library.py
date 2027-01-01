"""The games that a user may see."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, or_, select

from bastnexus.server.database import Database
from bastnexus.server.models import Store, StoreAccount, StoreCopy, StoreGame, User
from bastnexus.server.sessions import CurrentSession
from bastnexus.server.stores import epic, gog

router = APIRouter(prefix="/library", tags=["library"])


class Copy(BaseModel):
    """One person's copy of a game."""

    owner: str
    is_mine: bool
    removed: bool
    """No longer in the store account. Only your own copies can have this."""
    minutes_played: int | None
    """Empty when the store doesn't say."""
    last_played_at: datetime | None


class Game(BaseModel):
    """A game and everyone who owns it."""

    id: UUID
    store: Store
    title: str
    launch_url: str | None
    """Starts the game through the store's own program. Only for your own copies. GOG Galaxy only
    shows the game's page."""
    copies: list[Copy]


def _launch_url(game: StoreGame) -> str | None:
    match game.store:
        case Store.STEAM if game.store_id.isdecimal():
            return f"steam://rungameid/{game.store_id}"
        case Store.EPIC:
            return epic.launch_url(game.store_id)
        case Store.GOG if game.store_id.isdecimal():
            return gog.open_url(game.store_id)
        case _:
            return None


@router.get("")
async def list_games(session: CurrentSession, database: Database) -> list[Game]:
    """List your games, and those that others in the household don't keep private."""
    mine = StoreAccount.user_id == session.user_id
    shared = StoreAccount.is_private.is_(False) & StoreCopy.removed_at.is_(None)
    rows = await database.execute(
        select(StoreGame, StoreCopy, User.id, User.username)
        .join(StoreCopy, StoreCopy.game_id == StoreGame.id)
        .join(StoreAccount, StoreAccount.id == StoreCopy.account_id)
        .join(User, User.id == StoreAccount.user_id)
        .where(or_(mine, shared))
        .order_by(func.lower(StoreGame.title), StoreGame.id, func.lower(User.username))
    )
    games: dict[UUID, Game] = {}
    for store_game, copy, owner_id, owner in rows:
        game = games.setdefault(
            store_game.id,
            Game(
                id=store_game.id,
                store=store_game.store,
                title=store_game.title,
                launch_url=None,
                copies=[],
            ),
        )
        is_mine = owner_id == session.user_id
        removed = copy.removed_at is not None
        game.copies.append(
            Copy(
                owner=owner,
                is_mine=is_mine,
                removed=removed,
                minutes_played=copy.minutes_played,
                last_played_at=copy.last_played_at,
            )
        )
        if is_mine and not removed:
            game.launch_url = _launch_url(store_game)
    return list(games.values())
