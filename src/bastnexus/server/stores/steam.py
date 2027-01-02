"""Steam: signing in through its website, and its Web API."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

from httpx2 import AsyncClient, HTTPError, Response

from bastnexus.server.stores import KeyRefusedError, OwnedGame, StoreError, clean_text

API = "https://api.steampowered.com"
OPENID = "https://steamcommunity.com/openid/login"
_OPENID_VERSION = "http://specs.openid.net/auth/2.0"
_ANYONE = f"{_OPENID_VERSION}/identifier_select"
_CLAIMED_ID = re.compile(r"https://steamcommunity\.com/openid/id/([0-9]{17})")
# What Steam must vouch for. Anything unsigned could have been added on the way.
_MUST_BE_SIGNED = {"op_endpoint", "claimed_id", "identity", "return_to", "response_nonce"}

_PICTURES = "https://shared.steamstatic.com/store_item_assets"
_PICTURE_PATH = re.compile(r"steam/apps/[\w/-]+\.\w+(?:\?t=\d+)?", re.ASCII)

# A profile that always exists, to try a key with.
_SOMEONE = "76561197960287930"


def sign_in_url(origin: str, return_to: str) -> str:
    """Make the address of Steam's sign-in page, which sends the user back to *return_to*."""
    return f"{OPENID}?" + urlencode(
        {
            "openid.ns": _OPENID_VERSION,
            "openid.mode": "checkid_setup",
            "openid.return_to": return_to,
            "openid.realm": origin,
            "openid.identity": _ANYONE,
            "openid.claimed_id": _ANYONE,
        }
    )


async def verify_sign_in(http: AsyncClient, answer: Mapping[str, str], return_to: str) -> str:
    """Return the Steam ID that *answer* proves, after asking Steam whether it is genuine."""
    refused = StoreError("Steam did not confirm the sign-in")
    claimed = _CLAIMED_ID.fullmatch(answer.get("openid.claimed_id", ""))
    if (
        not claimed
        or answer.get("openid.mode") != "id_res"
        or answer.get("openid.op_endpoint") != OPENID
        or answer.get("openid.identity") != claimed[0]
        or answer.get("openid.return_to") != return_to
        or not _MUST_BE_SIGNED.issubset(answer.get("openid.signed", "").split(","))
    ):
        raise refused
    form = {key: value for key, value in answer.items() if key.startswith("openid.")}
    form["openid.mode"] = "check_authentication"
    try:
        response = await http.post(OPENID, data=form)
    except HTTPError:
        raise StoreError("Steam can't be reached") from None
    if response.status_code != 200 or "is_valid:true" not in response.text.splitlines():
        raise refused
    return claimed[1]


async def _call(http: AsyncClient, method: str, key: str, **query: str) -> dict[str, Any]:
    try:
        response = await http.get(f"{API}/{method}/", params={"key": key, **query})
    except HTTPError:
        # Not passed on: its text holds the address, and so the key.
        raise StoreError("Steam can't be reached") from None
    return _read(response)


def _read(response: Response) -> dict[str, Any]:
    if response.status_code in {401, 403}:
        raise KeyRefusedError("Steam refused the server's Steam key. An admin can replace it")
    if response.status_code == 429:
        raise StoreError("Steam is refusing requests for now. Try again later")
    try:
        answer = response.json()["response"] if response.status_code == 200 else None
    except ValueError, KeyError, TypeError:
        answer = None
    if not isinstance(answer, dict):
        raise StoreError("Steam answered with an error. Try again later")
    return answer


async def check_key(http: AsyncClient, key: str) -> None:
    """Raise when Steam does not accept *key*."""
    await _call(http, "ISteamUser/GetPlayerSummaries/v2", key, steamids=_SOMEONE)


async def profile_name(http: AsyncClient, key: str, steam_id: str) -> str:
    """Return the name that the user shows on Steam."""
    answer = await _call(http, "ISteamUser/GetPlayerSummaries/v2", key, steamids=steam_id)
    try:
        return clean_text(answer["players"][0]["personaname"])
    except KeyError, IndexError, TypeError:
        raise StoreError("Steam did not return the profile") from None


async def owned_games(http: AsyncClient, key: str, steam_id: str) -> list[OwnedGame]:
    """List every game of *steam_id*, or raise: never returns part of a library."""
    answer = await _call(
        http,
        "IPlayerService/GetOwnedGames/v1",
        key,
        steamid=steam_id,
        include_appinfo="true",
        include_played_free_games="true",
        # Not documented. Without it, Steam silently leaves out the games that its store marks
        # "Profile Features Limited".
        skip_unvetted_apps="false",
    )
    if "game_count" not in answer:
        raise StoreError(
            'Steam hides this library. In Steam, open Privacy Settings and set "Game details" '
            "to Public, then sync again"
        )
    try:
        games = [_game(entry) for entry in answer.get("games", [])]
    except KeyError, TypeError, ValueError, OverflowError, OSError:
        raise StoreError("Steam sent a list that BastNexus can't read") from None
    if len({game.store_id for game in games}) != answer["game_count"]:
        raise StoreError("Steam sent an incomplete list. Try again later")
    return games


def _game(entry: dict[str, Any]) -> OwnedGame:
    app_id = int(entry["appid"])
    # Steam uses the first day of 1970 for "before we kept track".
    played = int(entry.get("rtime_last_played", 0))
    return OwnedGame(
        store_id=str(app_id),
        title=clean_text(entry.get("name")) or f"Steam app {app_id}",
        minutes_played=int(entry.get("playtime_forever", 0)),
        last_played_at=datetime.fromtimestamp(played, UTC) if played > 86400 else None,
    )


async def pictures(http: AsyncClient, store_ids: Iterable[str]) -> dict[str, list[str]]:
    """Return the addresses of each game's pictures, best first. Needs no key."""
    question = {
        "ids": [{"appid": int(store_id)} for store_id in store_ids],
        "context": {"language": "english", "country_code": "US"},
        "data_request": {"include_assets": True},
    }
    try:
        response = await http.get(
            f"{API}/IStoreBrowseService/GetItems/v1/", params={"input_json": json.dumps(question)}
        )
    except HTTPError:
        raise StoreError("Steam can't be reached") from None
    try:
        return {
            str(item["appid"]): _addresses(item.get("assets") or {})
            for item in _read(response).get("store_items", [])
            if item.get("appid")
        }
    except KeyError, TypeError, AttributeError:
        raise StoreError("Steam sent a list that BastNexus can't read") from None


def _addresses(assets: dict[str, Any]) -> list[str]:
    form = str(assets.get("asset_url_format", ""))
    # The wide picture comes last. Old games and tools may have no other.
    names = [assets[kind] for kind in ("library_capsule", "header") if assets.get(kind)]
    paths = [form.replace("${FILENAME}", str(name)) for name in names]
    return [f"{_PICTURES}/{path}" for path in paths if _PICTURE_PATH.fullmatch(path)]
