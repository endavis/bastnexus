"""GOG: the requests that its Galaxy launcher and website make.

GOG has no official API for this. The client ID and client secret are those of Galaxy, as Heroic
uses them. The secret is public and protects nothing.
"""

from __future__ import annotations

import logging
import re
from contextlib import suppress
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from httpx2 import AsyncClient, HTTPError, Response

from bastnexus.server.stores import OwnedGame, Session, SignedOutError, StoreError, clean_text

logger = logging.getLogger(__name__)

NAME = "GOG"
WHAT_TO_COPY = "the whole address of the page that GOG ends on"

_CLIENT = (
    "46899977096215655",
    "9d85c43b1482497dbbce61f6e4aa173a433796eeae2ca8c5f6129f2dc4de46d9",
)
_REDIRECT = "https://embed.gog.com/on_login_success?origin=client"
_AUTH = "https://auth.gog.com"
_SITE = "https://embed.gog.com"
_PRODUCTS = "https://api.gog.com/v2/games"
_PICTURE = re.compile(r"(https://images\.gog(?:-statics)?\.com/[0-9a-f]{64})\.\w+")
_MOST_PAGES = 1000

SIGN_IN_URL = f"{_AUTH}/auth?" + urlencode(
    {
        "client_id": _CLIENT[0],
        "redirect_uri": _REDIRECT,
        "response_type": "code",
        "layout": "client2",
    }
)


def find_code(pasted: str) -> str | None:
    """Find the code in what the user copied: the page's address or only the code."""
    code = pasted.strip()
    if "code=" in code:
        try:
            code = parse_qs(urlsplit(code).query).get("code", [""])[0]
        except ValueError:
            return None
    return code if re.fullmatch(r"[A-Za-z0-9_-]{8,500}", code) else None


async def sign_in(http: AsyncClient, code: str) -> Session:
    """Use the code from the address that GOG sent the user to."""
    session = await _token(http, grant_type="authorization_code", code=code, redirect_uri=_REDIRECT)
    name = ""
    with suppress(StoreError):  # the code works only once, so don't fail over a name
        name = await _user_name(http, session.access_token)
    return replace(session, name=name or "GOG account")


async def renew(http: AsyncClient, refresh_token: str) -> Session:
    """Get new tokens. The old refresh token may stop working."""
    return await _token(http, grant_type="refresh_token", refresh_token=refresh_token)


async def _token(http: AsyncClient, **query: str) -> Session:
    query |= {"client_id": _CLIENT[0], "client_secret": _CLIENT[1]}
    try:
        response = await http.get(f"{_AUTH}/token", params=query)
    except HTTPError:
        # Not passed on: its text holds the address, and so the token.
        raise StoreError("GOG can't be reached") from None
    if response.status_code in {400, 401, 403}:
        raise SignedOutError("GOG no longer accepts this sign-in. Connect GOG again")
    answer = _read(response)
    try:
        return Session(
            access_token=str(answer["access_token"]),
            refresh_token=str(answer["refresh_token"]),
            account_id=str(answer["user_id"]),
        )
    except KeyError, TypeError:
        raise StoreError("GOG sent an answer that BastNexus can't read") from None


async def sign_out(http: AsyncClient, access_token: str) -> None:
    """Do nothing: GOG has no known way to end the session. It ends by itself."""


async def _get(http: AsyncClient, path: str, access_token: str, **query: str) -> Any:  # noqa: ANN401  # JSON can be anything; callers check it
    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        return _read(await http.get(f"{_SITE}/{path}", params=query, headers=headers))
    except HTTPError:
        raise StoreError("GOG can't be reached") from None


def _read(response: Response) -> Any:  # noqa: ANN401  # JSON can be anything; callers check it
    if response.status_code == 429:
        raise StoreError("GOG is refusing requests for now. Try again later")
    with suppress(ValueError):
        if response.status_code == 200:
            return response.json()
    raise StoreError("GOG answered with an error. Try again later")


async def _user_name(http: AsyncClient, access_token: str) -> str:
    """Return the name that the user has at GOG."""
    answer = await _get(http, "userData.json", access_token)
    return clean_text(answer.get("username")) if isinstance(answer, dict) else ""


async def owned_games(http: AsyncClient, session: Session) -> list[OwnedGame]:
    """List every game, or raise: never returns part of a library."""
    titles: dict[str, str] = {}
    pages = 1
    number = 1
    total = 0
    while number <= min(pages, _MOST_PAGES):
        page = await _get(
            http,
            "account/getFilteredProducts",
            session.access_token,
            mediaType="1",  # games, not films
            page=str(number),
        )
        try:
            titles |= {
                str(int(product["id"])): clean_text(product.get("title"))
                or f"GOG game {product['id']}"
                for product in page["products"]
            }
            pages = int(page["totalPages"])
            total = int(page["totalProducts"])
        except KeyError, TypeError, ValueError, AttributeError:
            raise StoreError("GOG sent a list that BastNexus can't read") from None
        number += 1
    if len(titles) != total:
        raise StoreError("GOG sent an incomplete list. Try again later")
    played = await _playtime(http, session) if titles else {}
    return [
        OwnedGame(
            store_id=product_id,
            title=title,
            minutes_played=minutes,
            last_played_at=last,
        )
        for product_id, title in titles.items()
        for minutes, last in [played.get(product_id, (None, None))]
    ]


async def _playtime(http: AsyncClient, session: Session) -> dict[str, tuple[int, datetime | None]]:
    """Return the minutes played and the last time, for the games that GOG has statistics on."""
    played: dict[str, tuple[int, datetime | None]] = {}
    try:
        name = quote(await _user_name(http, session.access_token), safe="")
        pages = 1
        number = 1
        while number <= min(pages, _MOST_PAGES):
            page = await _get(
                http,
                f"u/{name}/games/stats",
                session.access_token,
                sort="recent_playtime",
                order="desc",
                page=str(number),
            )
            for entry in page["_embedded"]["items"]:
                # One odd entry must not hide the others.
                with suppress(KeyError, TypeError, ValueError, AttributeError):
                    played[str(entry["game"]["id"])] = _statistics(entry["stats"])
            pages = int(page["pages"])
            number += 1
    except (StoreError, KeyError, TypeError, ValueError, AttributeError) as error:
        # These texts are ours or name a missing field, so they hold nothing private.
        reason = str(error) if isinstance(error, (StoreError, KeyError)) else type(error).__name__
        logger.warning("GOG's playtime can't be read: %s", reason)
        return {}
    return played


def _statistics(stats: Any) -> tuple[int, datetime | None]:  # noqa: ANN401  # JSON can be anything; the caller checks it
    """Read one game's statistics: by user, or an empty list if it was never played."""
    for mine in dict(stats).values():
        if "playtime" not in mine and "achievementsPercentage" in mine:
            return 0, None  # a game with achievements that was never played
        last = mine.get("lastSession")
        when = datetime.fromisoformat(last) if last else None
        if when and when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        return int(mine["playtime"]), when
    return 0, None


async def pictures(http: AsyncClient, store_id: str) -> list[str]:
    """Return the address of a game's box art. Anyone may ask for that."""
    try:
        response = await http.get(f"{_PRODUCTS}/{quote(store_id, safe='')}")
    except HTTPError:
        raise StoreError("GOG can't be reached") from None
    if response.status_code == 404:
        return []  # no longer sold
    answer = _read(response)
    try:
        address = str(answer["_links"]["boxArtImage"]["href"])
    except KeyError, TypeError:
        return []
    found = _PICTURE.fullmatch(address)
    return [f"{found[1]}_glx_vertical_cover.jpg"] if found else []


def open_url(store_id: str) -> str:
    """Make the link that shows a game in Galaxy. It has none that starts one."""
    return f"goggalaxy://openGameView/{store_id}"
