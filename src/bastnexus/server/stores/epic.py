"""Epic: the requests that its launcher makes.

Epic has no official API for this. The addresses, client ID and client secret are those of its
launcher, as Legendary, Heroic and Playnite use them. The secret is public and protects nothing.
"""

from __future__ import annotations

import re
from contextlib import suppress
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlencode

from httpx2 import AsyncClient, HTTPError, Response

from bastnexus.server.stores import Session, SignedOutError, StoreError, clean_text

NAME = "Epic"
WHAT_TO_COPY = "everything that Epic shows"

_CLIENT = ("34a02cf8f4414e29b15921876da36f9a", "daafbccc737745039dffe53d94fc76cf")
_OAUTH = "https://account-public-service-prod03.ol.epicgames.com/account/api/oauth"
_LIBRARY = "https://library-service.live.use1a.on.epicgames.com/library/api/public"
_CATALOG = "https://catalog-public-service-prod06.ol.epicgames.com/catalog/api/shared/namespace"
_MOST_PAGES = 1000
_MOBILE = {"Android", "IOS", "iOS"}
_PICTURES = ("DieselGameBoxTall", "OfferImageTall", "DieselGameBox")  # best first
_PICTURE_ADDRESS = re.compile(r"https://[\w.-]+\.(?:epicgames|unrealengine)\.com/[^\s?#]+")
_PICTURE_SIZE = "?w=360&h=480&resize=1"
_JWT = "eg1"  # Epic's name for the kind of token that its library service needs

_REDIRECT = f"https://www.epicgames.com/id/api/redirect?clientId={_CLIENT[0]}&responseType=code"
SIGN_IN_URL = f"https://www.epicgames.com/id/login?{urlencode({'redirectUrl': _REDIRECT})}"


@dataclass(frozen=True)
class Record:
    """Something in an Epic library, which has no title yet."""

    namespace: str
    item_id: str
    app_name: str


@dataclass(frozen=True)
class Item:
    """What Epic's catalog says about a record."""

    title: str
    is_game: bool
    windows_app: str | None
    """An item can also have an app for the Mac."""
    picture: str | None
    """The address of its box art."""


def find_code(pasted: str) -> str | None:
    """Find the code in what the user copied: Epic's whole answer or only the code."""
    found = re.search(r'"authorizationCode"\s*:\s*"(\w+)"', pasted)
    code = found[1] if found else pasted.strip().strip('"')
    return code if re.fullmatch(r"[A-Za-z0-9_]{8,200}", code) else None


async def sign_in(http: AsyncClient, code: str) -> Session:
    """Use the code that Epic showed the user."""
    return await _token(http, grant_type="authorization_code", code=code)


async def renew(http: AsyncClient, refresh_token: str) -> Session:
    """Get new tokens. The old refresh token may stop working."""
    return await _token(http, grant_type="refresh_token", refresh_token=refresh_token)


async def _token(http: AsyncClient, **form: str) -> Session:
    form["token_type"] = _JWT
    try:
        response = await http.post(f"{_OAUTH}/token", data=form, auth=_CLIENT)
    except HTTPError:
        raise StoreError("Epic can't be reached") from None
    if response.status_code in {400, 401, 403}:
        if "corrective_action_required" in response.text:
            raise StoreError(
                "Epic wants you to do something first, such as accepting new terms. Sign in at "
                "epicgames.com, then try again"
            )
        raise SignedOutError("Epic no longer accepts this sign-in. Connect Epic again")
    answer = _read(response)
    try:
        return Session(
            access_token=str(answer["access_token"]),
            refresh_token=str(answer["refresh_token"]),
            account_id=str(answer["account_id"]),
            name=clean_text(answer.get("displayName")) or "Epic account",
        )
    except KeyError, TypeError, AttributeError:
        raise StoreError("Epic sent an answer that BastNexus can't read") from None


async def sign_out(http: AsyncClient, access_token: str) -> None:
    """End the session at Epic, if that works. It would end by itself after a while."""
    with suppress(HTTPError):
        await http.delete(
            f"{_OAUTH}/sessions/kill/{quote(access_token, safe='')}", headers=_auth(access_token)
        )


def _auth(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


async def _get(http: AsyncClient, url: str, access_token: str, **query: str) -> Response:
    try:
        return await http.get(url, params=query, headers=_auth(access_token))
    except HTTPError:
        raise StoreError("Epic can't be reached") from None


def _read(response: Response) -> Any:  # noqa: ANN401  # JSON can be anything; callers check it
    if response.status_code == 429:
        raise StoreError("Epic is refusing requests for now. Try again later")
    try:
        if response.status_code == 200:
            return response.json()
    except ValueError:
        pass
    raise StoreError("Epic answered with an error. Try again later")


async def library(http: AsyncClient, access_token: str) -> list[Record]:
    """List what the account owns, without Unreal Engine assets and private test items."""
    records: list[Record] = []
    query = {"includeMetadata": "true"}
    for _ in range(_MOST_PAGES):
        page = _read(await _get(http, f"{_LIBRARY}/items", access_token, **query))
        try:
            records += [
                Record(entry["namespace"], entry["catalogItemId"], entry["appName"])
                for entry in page["records"]
                if entry.get("namespace") != "ue"
                and entry.get("sandboxType") != "PRIVATE"
                and all(entry.get(key) for key in ("namespace", "catalogItemId", "appName"))
            ]
            cursor = page["responseMetadata"].get("nextCursor")
        except KeyError, TypeError, AttributeError:
            raise StoreError("Epic sent a list that BastNexus can't read") from None
        if not cursor or cursor == query.get("cursor"):
            return records
        query["cursor"] = str(cursor)
    raise StoreError("Epic's list did not end")


async def item(http: AsyncClient, access_token: str, record: Record) -> Item | None:
    """Look up what *record* is, or return ``None`` when Epic's catalog doesn't have it."""
    response = await _get(
        http,
        f"{_CATALOG}/{quote(record.namespace, safe='')}/bulk/items",
        access_token,
        id=record.item_id,
        includeDLCDetails="true",
        includeMainGameDetails="true",
        country="US",
        locale="en",
    )
    if response.status_code == 404:
        return None
    answer = _read(response)
    try:
        found = answer.get(record.item_id)
        if not found:
            return None
        paths = {category.get("path") for category in found.get("categories") or []}
        releases = found.get("releaseInfo") or []
        platforms = {name for release in releases for name in release.get("platform") or []}
        only_mobile = bool(platforms) and platforms <= _MOBILE
        return Item(
            title=clean_text(found.get("title")) or record.app_name,
            is_game=not only_mobile and _is_game(paths, is_addon=bool(found.get("mainGameItem"))),
            windows_app=next(
                (
                    str(release["appId"])
                    for release in releases
                    if release.get("appId") and "Windows" in (release.get("platform") or [])
                ),
                None,
            ),
            picture=_picture(found.get("keyImages") or []),
        )
    except TypeError, AttributeError:
        raise StoreError("Epic sent an answer that BastNexus can't read") from None


def _picture(images: list[dict[str, Any]]) -> str | None:
    addresses = {
        image.get("type"): str(image.get("url")).split("?")[0].replace(" ", "%20")
        for image in images
    }
    for kind in _PICTURES:
        if _PICTURE_ADDRESS.fullmatch(addresses.get(kind, "")):
            return addresses[kind] + _PICTURE_SIZE
    return None


def _is_game(paths: set[str], *, is_addon: bool) -> bool:
    """Apply the rules of Playnite's Epic plugin.

    By default it also skips the games that Epic starts through the EA app or Ubisoft Connect.
    They are kept here, because the user owns them and Epic can start them.
    """
    if "applications" not in paths or paths & {"digitalextras", "plugins", "plugins/engine"}:
        return False
    return not is_addon or "addons/launchable" in paths


async def playtime(http: AsyncClient, session: Session) -> dict[str, int]:
    """Return the minutes played by app name, or nothing if Epic doesn't say."""
    account = quote(session.account_id, safe="")
    url = f"{_LIBRARY}/playtime/account/{account}/all"
    try:
        answer = _read(await _get(http, url, session.access_token))
        return {str(entry["artifactId"]): int(entry["totalTime"]) // 60 for entry in answer}
    except StoreError, KeyError, TypeError, ValueError:
        return {}


def launch_url(store_id: str) -> str:
    """Make the link that starts a game in Epic's launcher."""
    return f"com.epicgames.launcher://apps/{quote(store_id, safe='')}?action=launch&silent=true"
