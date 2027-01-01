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

# IGDB allows 4 requests per second. They are sent one at a time, with this pause after each.
_PAUSE_SECONDS = 0.3
_MOST_RESULTS = 500
_RENEW_EARLY_SECONDS = 3600

_SOURCES = {Store.STEAM: 1, Store.GOG: 5, Store.EPIC: 26}
_COMPUTERS = "(3,6,13,14)"  # Linux, Windows, DOS and Mac
_DETAILS = ("name", "summary", "first_release_date", "genres.name")
_SAFE_ID = re.compile(r"[\w.-]+", re.ASCII)
_SIGNS = re.compile("[™®©℠]")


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


class _BadQueryError(StoreError):
    """IGDB does not understand the question."""


def _details(entry: dict[str, Any]) -> Details:
    released = entry.get("first_release_date")
    return Details(
        id=int(entry["id"]),
        name=clean_text(entry["name"]),
        summary=clean_text(entry.get("summary")),
        released=None if released is None else datetime.fromtimestamp(released, UTC).date(),
        genres=tuple(clean_text(genre["name"]) for genre in entry.get("genres", [])),
    )


def _ids_at_igdb(store: Store, store_id: str) -> list[str]:
    """List what IGDB may know a store's game by.

    Epic has three IDs for each, and IGDB doesn't document which of them it uses.
    """
    parts = store_id.split(":") if store == Store.EPIC else [store_id]
    return [part for part in parts if _SAFE_ID.fullmatch(part)]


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
        """Find games by their IDs at *store*. Leaves out those that fit several games."""
        wanted = {store_id: _ids_at_igdb(store, store_id) for store_id in store_ids}
        uids = sorted({uid for found in wanted.values() for uid in found})
        if not uids:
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
        except KeyError, TypeError, ValueError, AttributeError, OverflowError, OSError:
            raise StoreError("IGDB sent something that BastNexus can't read") from None
        result = {}
        for store_id, its_uids in wanted.items():
            games = {id_: game for uid in its_uids for id_, game in known.get(uid, {}).items()}
            if len(games) == 1:
                (result[store_id],) = games.values()
        return result

    async def by_title(self, titles: Sequence[str]) -> dict[str, Details]:
        """Find computer games by their exact titles. Leaves out those that fit several games."""
        plain = {title: " ".join(_SIGNS.sub("", title).split()) for title in titles}
        # There is no documented way to have these in a query.
        usable = [
            title for title in titles if match_key(title) and not set(plain[title]) & set('"\\')
        ]
        if not usable:
            return {}
        names = " | ".join(f'name ~ "{plain[title]}"' for title in usable)
        try:
            answer = await self._ask(
                "games",
                f"fields {','.join(_DETAILS)}; where platforms = {_COMPUTERS} & ({names});"
                f" limit {_MOST_RESULTS};",
            )
            incomplete = len(answer) >= _MOST_RESULTS
        except _BadQueryError:
            answer, incomplete = [], True
        if incomplete:
            # One strange title must not keep the others from being found.
            if len(usable) == 1:
                return {}
            half = len(usable) // 2
            return await self.by_title(usable[:half]) | await self.by_title(usable[half:])
        known: defaultdict[str, dict[int, Details]] = defaultdict(dict)
        try:
            for game in map(_details, answer):
                known[match_key(game.name)][game.id] = game
        except KeyError, TypeError, ValueError, AttributeError, OverflowError, OSError:
            raise StoreError("IGDB sent something that BastNexus can't read") from None
        result = {}
        for title in usable:
            games = known.get(match_key(title), {})
            if len(games) == 1:
                (result[title],) = games.values()
        return result
