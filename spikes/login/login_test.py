"""Phase 0 prototype 3: sign in to each store from Python and list owned games.

    python3 login_test.py              # all three stores
    python3 login_test.py epic gog     # only some of them

Standard library only. Throwaway code. Run it in your own terminal: it asks for codes
that give access to your accounts. Codes, tokens and keys stay in memory and are never
printed or saved. summary.json gets counts and yes/no answers only.

Epic and GOG have no official API for this. The client IDs below are the store
launchers' own, as published in Legendary and heroic-gogdl.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from getpass import getpass
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, urlsplit

SUMMARY = Path(__file__).with_name("summary.json")
USER_AGENT = "library-test/0.1"

EPIC_ID = "34a02cf8f4414e29b15921876da36f9a"
EPIC_SECRET = "daafbccc737745039dffe53d94fc76cf"
EPIC_OAUTH = "https://account-public-service-prod03.ol.epicgames.com/account/api/oauth"
EPIC_LIBRARY = "https://library-service.live.use1a.on.epicgames.com/library/api/public/items"
EPIC_CATALOG = "https://catalog-public-service-prod06.ol.epicgames.com/catalog/api/shared/namespace"

GOG_ID = "46899977096215655"
GOG_SECRET = "9d85c43b1482497dbbce61f6e4aa173a433796eeae2ca8c5f6129f2dc4de46d9"
GOG_REDIRECT = "https://embed.gog.com/on_login_success?origin=client"

STEAM = "https://api.steampowered.com"


class StoreError(Exception):
    """A failure that is safe to print: never holds a URL, token, key or code."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib would send the Authorization header on to the new address."""

    def redirect_request(self, *args: object) -> None:
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def fetch(what: str, url: str, auth: str = "", form: dict[str, str] | None = None) -> object:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if auth:
        headers["Authorization"] = auth
    body = urlencode(form).encode() if form is not None else None
    request = urllib.request.Request(url, body, headers)
    try:
        with OPENER.open(request, timeout=20) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        try:
            detail = json.loads(error.read())
            code = detail.get("errorCode") or detail.get("error") or ""
        except (ValueError, AttributeError):
            detail, code = {}, ""
        if str(code).endswith("corrective_action_required"):
            print(f"  Epic wants you to do something first: {detail.get('correctiveAction')}")
            print(f"  Open this page, then start again: {detail.get('continuationUrl')}")
        raise StoreError(f"{what}: HTTP {error.code} {code}".strip()) from None
    except ValueError:
        raise StoreError(f"{what}: the reply was not JSON") from None
    except OSError as error:
        raise StoreError(f"{what}: {type(error).__name__}") from None


def show(titles: list[str]) -> None:
    for title in sorted(titles, key=str.lower)[:8]:
        print(f"    {title}")
    if len(titles) > 8:
        print(f"    ... and {len(titles) - 8} more")


# --- Epic ---------------------------------------------------------------------------


def epic_code(pasted: str) -> str:
    """Accept the whole JSON page or only the code."""
    found = re.search(r'"authorizationCode"\s*:\s*"(\w+)"', pasted)
    code = found[1] if found else pasted.strip().strip('"')
    if not re.fullmatch(r"\w{8,}", code):
        raise StoreError("That doesn't look like an authorizationCode")
    return code


def epic_token(**form: str) -> dict:
    basic = base64.b64encode(f"{EPIC_ID}:{EPIC_SECRET}".encode()).decode()
    form["token_type"] = "eg1"
    return fetch("Epic sign-in", f"{EPIC_OAUTH}/token", f"Basic {basic}", form)


def epic_page(auth: str, cursor: str = "") -> dict:
    query = {"includeMetadata": "true"} | ({"cursor": cursor} if cursor else {})
    return fetch("Epic library", f"{EPIC_LIBRARY}?{urlencode(query)}", auth)


def epic_details(auth: str, record: dict) -> dict | None:
    item = record["catalogItemId"]
    query = urlencode(
        {
            "id": item,
            "includeDLCDetails": "true",
            "includeMainGameDetails": "true",
            "country": "US",
            "locale": "en",
        }
    )
    namespace = quote(record["namespace"], safe="")
    try:
        reply = fetch("Epic catalog", f"{EPIC_CATALOG}/{namespace}/bulk/items?{query}", auth)
        return reply.get(item)
    except StoreError:
        return None


def epic() -> dict:
    redirect = f"https://www.epicgames.com/id/api/redirect?clientId={EPIC_ID}&responseType=code"
    print("  1. Open this page in a browser and sign in:\n")
    print(f"https://www.epicgames.com/id/login?redirectUrl={quote(redirect, safe='')}\n")
    print("  2. Epic then shows a short block of text. Copy the authorizationCode value.")
    code = epic_code(getpass("  3. Paste it here (nothing will appear) and press Enter: "))
    session = epic_token(grant_type="authorization_code", code=code)
    try:
        auth = f"Bearer {session['access_token']}"
        print("  Signed in. Listing games...")
        records, cursor = [], ""
        while True:
            page = epic_page(auth, cursor)
            records += page["records"]
            following = page.get("responseMetadata", {}).get("nextCursor") or ""
            if not following or following == cursor:
                break
            cursor = following
        ids = ("namespace", "catalogItemId", "appName")
        records = [r for r in records if r.get("namespace") != "ue"]  # Unreal Engine assets
        usable = [r for r in records if all(r.get(key) for key in ids)]
        print(f"  Looking up {len(usable)} titles, one request each...")
        with ThreadPoolExecutor(4) as pool:
            details = list(pool.map(lambda r: epic_details(auth, r), usable))
        titles, dlc, other = [], 0, 0
        for info in details:
            paths = {c.get("path") for c in (info or {}).get("categories") or []}
            if not info:
                continue
            if info.get("mainGameItem"):
                dlc += 1
            elif "games" in paths:
                titles.append(info.get("title") or "?")
            else:
                other += 1
        print(f"  {len(titles)} games, {dlc} DLC, {other} other items")
        show(titles)
        print("  Renewing the sign-in...")
        renewed = epic_token(grant_type="refresh_token", refresh_token=session["refresh_token"])
        session = renewed
        epic_page(f"Bearer {session['access_token']}")
        return {
            "games": len(titles),
            "dlc": dlc,
            "other_items": other,
            "records_missing_launch_ids": len(records) - len(usable),
            "title_lookups_failed": sum(info is None for info in details),
            "renewed_and_listed_again": True,
            "access_token_seconds": renewed.get("expires_in"),
            "refresh_token_seconds": renewed.get("refresh_expires"),
            "has_game_from_launch_test": "Dark Deity" in titles,
        }
    finally:
        epic_sign_out(session["access_token"])


def epic_sign_out(token: str) -> None:
    request = urllib.request.Request(
        f"{EPIC_OAUTH}/sessions/kill/{quote(token, safe='')}",
        headers={"User-Agent": USER_AGENT, "Authorization": f"Bearer {token}"},
        method="DELETE",
    )
    try:
        OPENER.open(request, timeout=20).close()
        print("  Signed this script out of Epic.")
    except OSError:
        print("  Could not sign out of Epic. The session expires by itself.")


# --- GOG ----------------------------------------------------------------------------


def gog_code(pasted: str) -> str:
    """Accept the whole address or only the code."""
    pasted = pasted.strip()
    code = parse_qs(urlsplit(pasted).query).get("code", [""])[0] if "://" in pasted else pasted
    if not re.fullmatch(r"[\w-]{8,}", code):
        raise StoreError("No code found. Copy the address after signing in, while it has code= in it")
    return code


def gog_token(**form: str) -> dict:
    query = {"client_id": GOG_ID, "client_secret": GOG_SECRET, **form}
    return fetch("GOG sign-in", f"https://auth.gog.com/token?{urlencode(query)}")


def gog_page(auth: str, page: int) -> dict:
    url = "https://embed.gog.com/account/getFilteredProducts"
    return fetch("GOG library", f"{url}?mediaType=1&page={page}", auth)


def gog() -> dict:
    query = {
        "client_id": GOG_ID,
        "redirect_uri": GOG_REDIRECT,
        "response_type": "code",
        "layout": "client2",
    }
    print("  1. Open this page in a browser and sign in:\n")
    print(f"https://auth.gog.com/auth?{urlencode(query)}\n")
    print("  2. You end up on an empty or plain page. Copy its full address.")
    code = gog_code(getpass("  3. Paste it here (nothing will appear) and press Enter: "))
    session = gog_token(grant_type="authorization_code", code=code, redirect_uri=GOG_REDIRECT)
    auth = f"Bearer {session['access_token']}"
    print("  Signed in. Listing games...")
    first = gog_page(auth, 1)
    products = list(first["products"])
    for number in range(2, int(first.get("totalPages") or 1) + 1):
        products += gog_page(auth, number)["products"]
    games = {str(p["id"]): p.get("title") or "?" for p in products if p.get("id")}
    print(f"  {len(games)} games")
    show(list(games.values()))
    print("  Renewing the sign-in...")
    renewed = gog_token(grant_type="refresh_token", refresh_token=session["refresh_token"])
    gog_page(f"Bearer {renewed['access_token']}", 1)
    return {
        "games": len(games),
        "total_reported_by_gog": first.get("totalProducts"),
        "products_missing_id": sum(not p.get("id") for p in products),
        "renewed_and_listed_again": True,
        "access_token_seconds": renewed.get("expires_in"),
        "has_game_from_launch_test": "1207658787" in games,
    }


# --- Steam --------------------------------------------------------------------------


def steam_id(pasted: str, key: str) -> str:
    """Accept a 17-digit ID, a profile address or a custom profile name."""
    name = pasted.strip().rstrip("/").rsplit("/", 1)[-1]
    if re.fullmatch(r"\d{17}", name):
        return name
    if not re.fullmatch(r"[\w-]+", name):
        raise StoreError("That doesn't look like a Steam profile")
    query = urlencode({"key": key, "vanityurl": name})
    reply = fetch("Steam profile", f"{STEAM}/ISteamUser/ResolveVanityURL/v1/?{query}")
    found = reply.get("response", {}).get("steamid")
    if not found:
        raise StoreError("Steam found no profile with that name")
    return found


def steam() -> dict:
    print("  1. Get a free key at https://steamcommunity.com/dev/apikey")
    print("     (any domain name works, such as localhost)")
    key = getpass("  2. Paste the key here (nothing will appear) and press Enter: ").strip()
    if not re.fullmatch(r"[0-9A-Fa-f]{32}", key):
        raise StoreError("A Steam key is 32 letters and digits")
    profile = steam_id(input("  3. Your Steam profile address or 17-digit Steam ID: "), key)
    query = urlencode(
        {
            "key": key,
            "steamid": profile,
            "include_appinfo": "true",
            "include_played_free_games": "true",
        }
    )
    reply = fetch("Steam library", f"{STEAM}/IPlayerService/GetOwnedGames/v1/?{query}")
    response = reply.get("response", {})
    if "games" not in response:
        raise StoreError(
            "Steam returned no list. Check the profile, and that Game details is public "
            "in Steam's privacy settings"
        )
    games = {game["appid"]: game.get("name") or "?" for game in response["games"]}
    print(f"  {len(games)} games")
    show(list(games.values()))
    return {
        "games": len(games),
        "total_reported_by_steam": response.get("game_count"),
        "games_without_a_name": list(games.values()).count("?"),
        "games_with_playtime": sum(bool(g.get("playtime_forever")) for g in response["games"]),
        "has_game_from_launch_test": 613830 in games,
    }


STORES: dict[str, Callable[[], dict]] = {"steam": steam, "epic": epic, "gog": gog}


def main() -> None:
    parser = argparse.ArgumentParser(description="Sign in to game stores and list owned games.")
    parser.add_argument("stores", nargs="*", help="steam, epic, gog (default: all)")
    chosen = parser.parse_args().stores or list(STORES)
    if unknown := set(chosen) - set(STORES):
        parser.error(f"unknown store: {', '.join(sorted(unknown))}")
    summary = json.loads(SUMMARY.read_text(encoding="utf-8")) if SUMMARY.exists() else {}
    for name in chosen:
        print(f"\n=== {name.upper()} (Ctrl+C skips this store)")
        try:
            result = {"ok": True, **STORES[name]()}
            print("  PASSED")
        except StoreError as error:
            result = {"ok": False, "error": str(error)}
            print(f"  FAILED: {error}")
        except (KeyError, TypeError, AttributeError) as error:
            # Only the type: the message could contain part of a reply.
            result = {"ok": False, "error": f"unexpected reply format ({type(error).__name__})"}
            print(f"  FAILED: {result['error']}")
        except (KeyboardInterrupt, EOFError):
            print("\n  Skipped")
            continue
        summary[name] = {"time": datetime.now().isoformat(timespec="seconds"), **result}
        SUMMARY.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nSummary, without account details: {SUMMARY}")


if __name__ == "__main__":
    main()
