"""IGDB, an online game database. Its API belongs to Twitch, which also hands out the access."""

from __future__ import annotations

import asyncio
import re
import time
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from httpx2 import AsyncClient, HTTPError, Response

from bastnexus.server.matching import match_key
from bastnexus.server.models import Store
from bastnexus.server.stores import KeyRefusedError, StoreError, clean_text

SIGN_IN_URL = "https://id.twitch.tv/oauth2/token"  # an address, not a secret
API = "https://api.igdb.com/v4"
IMAGES = "https://images.igdb.com/igdb/image/upload"

# IGDB allows 4 requests per second. They are sent one at a time, with this pause after each.
_PAUSE_SECONDS = 0.3
_MOST_RESULTS = 500
_RENEW_EARLY_SECONDS = 3600

_SOURCES = {Store.STEAM: 1, Store.GOG: 5, Store.EPIC: 26}
_COMPUTERS = "(3,6,13,14)"  # Linux, Windows, DOS and Mac
_DETAILS = ("name", "summary", "first_release_date", "genres.name", "cover.image_id")
_JPEG = b"\xff\xd8\xff"
_MOST_IMAGE_BYTES = 1_000_000
_SAFE_ID = re.compile(r"[\w.-]+", re.ASCII)
_REMOVED = re.compile(r'[™®©℠"\\]')
_CANDIDATES = (
    f"fields {','.join(_DETAILS)},alternative_names.name,external_games.external_game_source;"
    f" where platforms = {_COMPUTERS}"
)
_UNREADABLE = (KeyError, TypeError, ValueError, AttributeError, OverflowError, OSError)


@dataclass(frozen=True)
class Credentials:
    """What Twitch gives an app."""

    client_id: str
    client_secret: str


@dataclass(frozen=True)
class Details:
    """What IGDB says about a game."""

    id: int
    name: str
    summary: str
    released: date | None
    genres: tuple[str, ...]
    cover: str | None
    """The ID of its cover image."""


class _BadQueryError(StoreError):
    """IGDB does not understand the question."""


def _details(entry: dict[str, Any]) -> Details:
    released = entry.get("first_release_date")
    cover = str((entry.get("cover") or {}).get("image_id", ""))
    return Details(
        id=int(entry["id"]),
        name=clean_text(entry["name"]),
        summary=clean_text(entry.get("summary")),
        released=None if released is None else datetime.fromtimestamp(released, UTC).date(),
        genres=tuple(clean_text(genre["name"]) for genre in entry.get("genres", [])),
        cover=cover if _SAFE_ID.fullmatch(cover) else None,
    )


async def get_cover(http: AsyncClient, image_id: str) -> bytes | None:
    """Fetch a cover of at most 264 x 374 pixels. Returns nothing if IGDB has no such image."""
    try:
        response = await http.get(f"{IMAGES}/t_cover_big/{image_id}.jpg")
    except HTTPError:
        raise StoreError("IGDB's images can't be reached") from None
    if response.status_code == 404:
        return None
    if response.status_code != 200:
        raise StoreError("IGDB answered with an error instead of a cover")
    image = response.content
    return image if image.startswith(_JPEG) and len(image) <= _MOST_IMAGE_BYTES else None


@dataclass(frozen=True)
class _Candidate:
    """A game that may be the one."""

    details: Details
    other_names: tuple[str, ...]
    sources: frozenset[int]
    """The stores that sell it, by IGDB's numbers."""


def _candidates(answer: list[dict[str, Any]]) -> list[_Candidate]:
    try:
        return [
            _Candidate(
                details=_details(entry),
                other_names=tuple(
                    clean_text(other.get("name")) for other in entry.get("alternative_names", [])
                ),
                sources=frozenset(
                    sold.get("external_game_source", 0) for sold in entry.get("external_games", [])
                ),
            )
            for entry in answer
        ]
    except _UNREADABLE:
        raise StoreError("IGDB sent something that BastNexus can't read") from None


def _fitting(found: list[_Candidate], key: str) -> list[_Candidate]:
    """Choose the games with a title, or else those that are also known by it."""
    return [game for game in found if match_key(game.details.name) == key] or [
        game for game in found if key in map(match_key, game.other_names)
    ]


def _only(found: list[_Candidate], store: Store) -> Details | None:
    """Return the only candidate, or the only one that *store* sells."""
    games = {game.details.id: game for game in found}
    if len(games) > 1:
        games = {id_: game for id_, game in games.items() if _SOURCES[store] in game.sources}
    return next(iter(games.values())).details if len(games) == 1 else None


def _plain(title: str) -> str:
    """Remove what IGDB's titles don't have, and what would end a text in a query."""
    return " ".join(_REMOVED.sub(" ", title).split())


class Igdb:
    """A connection with one app's credentials."""

    def __init__(self, http: AsyncClient, credentials: Credentials) -> None:
        self._http = http
        self.credentials = credentials
        self._token: str | None = None
        self._renew_at = 0.0

    async def sign_in(self) -> None:
        """Get a token. Raises ``KeyRefusedError`` when Twitch does not accept the credentials."""
        form = {
            "client_id": self.credentials.client_id,
            "client_secret": self.credentials.client_secret,
            "grant_type": "client_credentials",
        }
        try:
            response = await self._http.post(SIGN_IN_URL, data=form)
        except HTTPError:
            raise StoreError("Twitch can't be reached") from None
        if response.status_code in {400, 401, 403}:
            raise KeyRefusedError("Twitch does not accept this client ID and secret")
        try:
            answer = response.json() if response.status_code == 200 else {}
            self._token = str(answer["access_token"])
            self._renew_at = time.monotonic() + int(answer["expires_in"]) - _RENEW_EARLY_SECONDS
        except ValueError, KeyError, TypeError:
            raise StoreError("Twitch answered with an error. Try again later") from None

    async def _ask(self, endpoint: str, query: str) -> list[dict[str, Any]]:
        if time.monotonic() >= self._renew_at:
            await self.sign_in()
        response = await self._post(endpoint, query)
        if response.status_code == 401:  # the token was withdrawn
            await self.sign_in()
            response = await self._post(endpoint, query)
        if response.status_code == 400:
            raise _BadQueryError("IGDB did not understand BastNexus")
        try:
            answer = response.json() if response.status_code == 200 else None
        except ValueError:
            answer = None
        if not isinstance(answer, list):
            raise StoreError("IGDB answered with an error")
        return answer

    async def _post(self, endpoint: str, query: str) -> Response:
        headers = {
            "Client-ID": self.credentials.client_id,
            "Authorization": f"Bearer {self._token}",
        }
        try:
            return await self._http.post(f"{API}/{endpoint}", content=query, headers=headers)
        except HTTPError:
            raise StoreError("IGDB can't be reached") from None
        finally:
            await asyncio.sleep(_PAUSE_SECONDS)

    async def by_store_id(self, store: Store, store_ids: Iterable[str]) -> dict[str, Details]:
        """Find games by their IDs at *store*. Leaves out those that fit several games.

        Finds nothing for Epic: what IGDB has there is none of the IDs in Epic's library.
        """
        uids = [store_id for store_id in store_ids if _SAFE_ID.fullmatch(store_id)]
        if not uids or store == Store.EPIC:
            return {}
        quoted = ",".join(f'"{uid}"' for uid in uids)
        answer = await self._ask(
            "external_games",
            f"fields uid,{','.join(f'game.{field}' for field in _DETAILS)};"
            f" where external_game_source = {_SOURCES[store]} & uid = ({quoted});"
            f" limit {_MOST_RESULTS};",
        )
        known: defaultdict[str, dict[int, Details]] = defaultdict(dict)
        try:
            for entry in answer:
                if isinstance(entry.get("game"), dict):
                    game = _details(entry["game"])
                    known[str(entry["uid"])][game.id] = game
        except _UNREADABLE:
            raise StoreError("IGDB sent something that BastNexus can't read") from None
        return {
            uid: game for uid, games in known.items() if len(games) == 1 for game in games.values()
        }

    async def by_title(self, store: Store, titles: Iterable[str]) -> dict[str, Details]:
        """Find computer games at *store* by title. Leaves out those that fit several games."""
        keys = {title: match_key(title) for title in titles}
        usable = [title for title, key in keys.items() if key]
        candidates = await self._exactly(usable)
        result = {}
        for title in usable:
            # The comparison at IGDB minds punctuation. Its search doesn't, but takes one
            # request for each title.
            found = [game for game in candidates if match_key(game.details.name) == keys[title]]
            if not found:
                found = _fitting(await self._search(title), keys[title])
            if game := _only(found, store):
                result[title] = game
        return result

    async def _exactly(self, titles: Sequence[str]) -> list[_Candidate]:
        if not titles:
            return []
        names = " | ".join(f'name ~ "{_plain(title)}"' for title in titles)
        try:
            answer = await self._ask("games", f"{_CANDIDATES} & ({names}); limit {_MOST_RESULTS};")
            if len(answer) < _MOST_RESULTS:
                return _candidates(answer)
        except _BadQueryError:
            pass
        # One strange title must not keep the others from being found.
        if len(titles) == 1:
            return []
        half = len(titles) // 2
        return await self._exactly(titles[:half]) + await self._exactly(titles[half:])

    async def _search(self, title: str) -> list[_Candidate]:
        try:
            answer = await self._ask("games", f'search "{_plain(title)}"; {_CANDIDATES}; limit 50;')
        except _BadQueryError:
            return []
        return _candidates(answer)
