"""The games that a user may see."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased

from bastnexus.server import matching
from bastnexus.server.covers import media_type
from bastnexus.server.database import Database
from bastnexus.server.models import (
    Cover,
    Game,
    IgdbGame,
    Store,
    StoreAccount,
    StoreCopy,
    StoreGame,
    User,
)
from bastnexus.server.sessions import CurrentSession, require_admin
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


class Entry(BaseModel):
    """A game at one store, and everyone who owns it there."""

    id: UUID
    store: Store
    title: str
    launch_url: str | None
    """Starts the game through the store's own program. Only for your own copies. GOG Galaxy only
    shows the game's page."""
    copies: list[Copy]


class GameInfo(BaseModel):
    """A game, with every store that somebody you can see owns it in."""

    id: UUID
    title: str
    released: date | None
    genres: list[str]
    summary: str
    """These three are empty when IGDB isn't set up, or doesn't know the game."""
    cover: UUID | None
    """From IGDB, or else from a store."""
    entries: list[Entry]


@dataclass
class _Known:
    """What is known about store entries, by their IDs."""

    details: dict[UUID, IgdbGame] = field(default_factory=dict)
    covers: dict[UUID, UUID] = field(default_factory=dict)
    artwork: dict[UUID, UUID] = field(default_factory=dict)


class JoinRequest(BaseModel):
    """The game that is the same one."""

    other_id: UUID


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


def _info(game_id: UUID, entries: list[Entry], known: _Known) -> GameInfo:
    """Describe a game by what the viewer may see of it."""
    ids = [entry.id for entry in entries]
    details = next((known.details[id_] for id_ in ids if id_ in known.details), None)
    pictures = [
        covers[id_] for covers in (known.covers, known.artwork) for id_ in ids if id_ in covers
    ]
    return GameInfo(
        id=game_id,
        title=entries[0].title,
        released=details.released if details else None,
        genres=details.genres if details else [],
        summary=details.summary if details else "",
        cover=pictures[0] if pictures else None,
        entries=entries,
    )


@router.get("")
async def list_games(session: CurrentSession, database: Database) -> list[GameInfo]:
    """List your games, and those that others in the household don't keep private."""
    mine = StoreAccount.user_id == session.user_id
    shared = StoreAccount.is_private.is_(False) & StoreCopy.removed_at.is_(None)
    store_cover = aliased(Cover)
    rows = await database.execute(
        select(
            Game.id,
            StoreGame,
            StoreCopy,
            User.id,
            User.username,
            IgdbGame,
            Cover.id,
            store_cover.id,
        )
        .join(StoreGame, StoreGame.game_id == Game.id)
        .outerjoin(IgdbGame, IgdbGame.id == StoreGame.igdb_id)
        .outerjoin(Cover, (Cover.image_id == IgdbGame.cover) & Cover.image.is_not(None))
        .outerjoin(store_cover, store_cover.image_id == StoreGame.artwork)
        .join(StoreCopy, StoreCopy.game_id == StoreGame.id)
        .join(StoreAccount, StoreAccount.id == StoreCopy.account_id)
        .join(User, User.id == StoreAccount.user_id)
        .where(or_(mine, shared))
        .order_by(func.lower(User.username), StoreAccount.id)
    )
    entries: dict[UUID, Entry] = {}
    games: defaultdict[UUID, list[Entry]] = defaultdict(list)
    known = _Known()
    for game_id, store_game, copy, owner_id, owner, igdb_game, cover_id, artwork_id in rows:
        entry = entries.get(store_game.id)
        if entry is None:
            entry = entries[store_game.id] = Entry(
                id=store_game.id,
                store=store_game.store,
                title=store_game.title,
                launch_url=None,
                copies=[],
            )
            games[game_id].append(entry)
            if igdb_game:
                known.details[entry.id] = igdb_game
            if cover_id:
                known.covers[entry.id] = cover_id
            if artwork_id:
                known.artwork[entry.id] = artwork_id
        is_mine = owner_id == session.user_id
        removed = copy.removed_at is not None
        entry.copies.append(
            Copy(
                owner=owner,
                is_mine=is_mine,
                removed=removed,
                minutes_played=copy.minutes_played,
                last_played_at=copy.last_played_at,
            )
        )
        if is_mine and not removed:
            entry.launch_url = _launch_url(store_game)
    order = list(Store)
    for found in games.values():
        found.sort(key=lambda entry: (order.index(entry.store), entry.title, entry.id))
    return sorted(
        (_info(id_, found, known) for id_, found in games.items()),
        key=lambda game: (game.title.casefold(), game.id),
    )


@router.get("/covers/{cover_id}", response_class=Response)
async def get_cover(cover_id: UUID, _: CurrentSession, database: Database) -> Response:
    """Return a cover. Its address never gets another image, so browsers may keep it."""
    image = await database.scalar(select(Cover.image).where(Cover.id == cover_id))
    if image is None:
        raise HTTPException(404, "No such cover")
    headers = {
        "Cache-Control": "private, max-age=31536000, immutable",
        "X-Content-Type-Options": "nosniff",
    }
    return Response(image, media_type=media_type(image), headers=headers)


@router.post("/games/{game_id}/join", status_code=204, dependencies=[Depends(require_admin)])
async def join_games(game_id: UUID, body: JoinRequest, database: Database) -> None:
    """Make two games one, for everyone."""
    if game_id == body.other_id:
        raise HTTPException(422, "Choose another game")
    if not await matching.join(database, game_id, body.other_id):
        raise HTTPException(404, "No such game")
    await database.commit()


@router.post("/entries/{entry_id}/separate", status_code=204, dependencies=[Depends(require_admin)])
async def separate_entry(entry_id: UUID, database: Database) -> None:
    """Make one store's version a game of its own, for everyone."""
    if not await matching.separate(database, entry_id):
        raise HTTPException(404, "No such game")
    await database.commit()
