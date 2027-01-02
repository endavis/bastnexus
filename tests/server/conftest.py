"""A PostgreSQL database and a running server for the tests that need them."""

from __future__ import annotations

import asyncio
import itertools
import json
import os
import re
import time
from collections.abc import Callable, Iterator
from typing import Any
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit

import httpx2
import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import create_async_engine

from bastnexus.server.app import create_app
from bastnexus.server.database import migrate
from bastnexus.server.sessions import CSRF_HEADER
from bastnexus.server.settings import Settings, load_settings

PASSWORD = "correct horse battery"
SECRET_KEY = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
STEAM_KEY = "0123456789ABCDEF0123456789ABCDEF"
ERIC_ON_STEAM = "76561190000000001"


def connect(settings: Settings) -> psycopg.Connection:
    """Connect without the code under test."""
    return psycopg.connect(
        host=settings.database_host,
        port=settings.database_port,
        dbname=settings.database_name,
        user=settings.database_user,
        password=settings.database_password.get_secret_value(),
        autocommit=True,
    )


@pytest.fixture
def empty_database() -> Iterator[Settings]:
    """A new database without tables, so that no test touches a real one."""
    if "BASTNEXUS_DATABASE_HOST" not in os.environ:
        pytest.skip("BASTNEXUS_DATABASE_HOST is not set")
    admin = load_settings()
    worker = os.environ.get("PYTEST_XDIST_WORKER", "main")
    name = f"bastnexus_test_{worker}"
    drop = sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
    with connect(admin) as connection:
        connection.execute(drop)
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        yield admin.model_copy(update={"database_name": name})
        connection.execute(drop)


@pytest.fixture
def database(empty_database: Settings) -> Settings:
    """A new database with its tables."""

    async def prepare() -> None:
        engine = create_async_engine(empty_database.database_url)
        await migrate(engine)
        await engine.dispose()

    asyncio.run(prepare())
    return empty_database


def wait_until(happened: Callable[[], bool]) -> None:
    """Wait for something that happens in the background."""
    for _ in range(500):
        if happened():
            return
        time.sleep(0.02)
    raise AssertionError("it did not happen in time")


def wait_for_syncs(client: TestClient) -> None:
    """Wait until none of the user's accounts is syncing."""

    def ended() -> bool:
        accounts = client.get("/api/v1/stores").json()["accounts"]
        return not any(found["is_syncing"] for found in accounts)

    wait_until(ended)


def wait_until_ready(client: TestClient) -> None:
    """Wait for the migrations, which run after the server starts to answer."""
    for _ in range(200):
        if client.get("/api/v1/health/ready").status_code == 200:
            return
        time.sleep(0.05)
    raise AssertionError("the server did not become ready")


class FakeSteam:
    """A stand-in for Steam's website and Web API. Tests change its libraries and answers."""

    def __init__(self) -> None:
        self.libraries: dict[str, list[dict[str, Any]]] = {}
        self.hidden: set[str] = set()
        self.assets: dict[int, dict[str, str]] = {}
        """The names of games' pictures."""
        self.limited: set[int] = set()
        """Games with limited profile features, which Steam lists only when asked to."""
        self.answer: Callable[[], httpx2.Response] | None = None
        """Replaces the answer to every request for a library."""
        self.genuine: set[str] = set()

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        """Answer the server."""
        if "GetItems" in request.url.path:
            asked = json.loads(request.url.params["input_json"])["ids"]
            items = [
                {"appid": app["appid"], "assets": self.assets.get(app["appid"], {})}
                for app in asked
            ]
            return httpx2.Response(200, json={"response": {"store_items": items}})
        if request.url.path == "/openid/login":
            form = dict(parse_qsl(request.content.decode()))
            # Like the real one, confirms each sign-in once.
            asked = form["openid.mode"] == "check_authentication"
            valid = asked and form["openid.sig"] in self.genuine
            self.genuine.discard(form["openid.sig"])
            return httpx2.Response(200, text=f"ns:x\nis_valid:{'true' if valid else 'false'}\n")
        query = request.url.params
        if query["key"] != STEAM_KEY:
            return httpx2.Response(403, text="Forbidden")
        if "GetPlayerSummaries" in request.url.path:
            players = [{"personaname": f"Player {query['steamids'][-1]}"}]
            return httpx2.Response(200, json={"response": {"players": players}})
        if self.answer:
            return self.answer()
        if query["steamid"] in self.hidden:
            return httpx2.Response(200, json={"response": {}})
        games = self.libraries.get(query["steamid"], [])
        if query.get("skip_unvetted_apps") != "false":
            games = [game for game in games if game["appid"] not in self.limited]
        return httpx2.Response(200, json={"response": {"game_count": len(games), "games": games}})

    def sign_in(self, url: str, steam_id: str) -> str:
        """Sign in on Steam's page at *url*, and return the address it sends the browser to."""
        asked = {key: values[0] for key, values in parse_qs(urlsplit(url).query).items()}
        signature = f"signature-{len(self.genuine)}-{steam_id}"
        self.genuine.add(signature)
        claimed = f"https://steamcommunity.com/openid/id/{steam_id}"
        answer = {
            "openid.ns": asked["openid.ns"],
            "openid.mode": "id_res",
            "openid.op_endpoint": "https://steamcommunity.com/openid/login",
            "openid.claimed_id": claimed,
            "openid.identity": claimed,
            "openid.return_to": asked["openid.return_to"],
            "openid.response_nonce": "2027-01-01T00:00:00Zabc",
            "openid.assoc_handle": "1",
            "openid.signed": "signed,op_endpoint,claimed_id,identity,return_to,response_nonce",
            "openid.sig": signature,
        }
        return f"{asked['openid.return_to']}&{urlencode(answer)}"


class FakeEpic:
    """A stand-in for Epic with one account. Tests change what it owns and how it answers."""

    PAGE = 2

    def __init__(self) -> None:
        self.code = "c0de" * 8
        self.refresh_token = ""
        self.access_token = ""
        self.account_id = "epic-account-1"
        self.signed_out: list[str] = []
        self.records: list[dict[str, Any]] = []
        self.catalog: dict[str, dict[str, Any]] = {}
        self.playtime: Any = []
        self.looked_up: list[str] = []
        self.failing: dict[str, int] = {}
        """Error codes to answer with, by a part of the path."""
        self._tokens = 0

    def own(
        self, item: str, title: str, *apps: str, paths: tuple[str, ...] = ("games",), **more: object
    ) -> None:
        """Add something to the library and the catalog."""
        for app in apps or (f"{item}App",):
            ids = {"namespace": f"{item}-ns", "catalogItemId": item, "appName": app}
            self.records.append({**ids, "sandboxType": "PUBLIC"})
        categories = [{"path": path} for path in ("applications", *paths)]
        self.catalog[item] = {"title": title, "categories": categories, **more}

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        """Answer the server."""
        path = request.url.path
        for part, status in self.failing.items():
            if part in path:
                return httpx2.Response(status, json={"errorCode": "errors.test"})
        if path.endswith("/oauth/token"):
            return self._token(dict(parse_qsl(request.content.decode())))
        if request.headers["Authorization"] != f"Bearer {self.access_token}":
            return httpx2.Response(401, json={"errorCode": "errors.test"})
        if "/sessions/kill/" in path:
            self.signed_out.append(path.rsplit("/", 1)[1])
            return httpx2.Response(204)
        if "/playtime/" in path:
            return httpx2.Response(200, json=self.playtime)
        if path.endswith("/bulk/items"):
            item = request.url.params["id"]
            self.looked_up.append(item)
            found = {item: self.catalog[item]} if item in self.catalog else {}
            return httpx2.Response(200, json=found)
        start = int(request.url.params.get("cursor", "0"))
        end = start + self.PAGE
        more = {"nextCursor": str(end)} if end < len(self.records) else {}
        page = {"records": self.records[start:end], "responseMetadata": more}
        return httpx2.Response(200, json=page)

    def _token(self, form: dict[str, str]) -> httpx2.Response:
        by_code = form["grant_type"] == "authorization_code" and form["code"] == self.code
        by_renewal = self.refresh_token and form.get("refresh_token") == self.refresh_token
        if not by_code and not by_renewal:
            return httpx2.Response(400, json={"errorCode": "errors.test.invalid"})
        if by_code:
            self.code = "used"
        self._tokens += 1
        # Like a strict server, makes the old tokens useless.
        self.access_token = f"access-{self._tokens}"
        self.refresh_token = f"refresh-{self._tokens}"
        answer = {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "account_id": self.account_id,
            "displayName": "Eric on Epic",
        }
        return httpx2.Response(200, json=answer)


@pytest.fixture
def steam() -> FakeSteam:
    """Steam, as the server sees it."""
    return FakeSteam()


@pytest.fixture
def epic() -> FakeEpic:
    """Epic, as the server sees it."""
    return FakeEpic()


class FakeGog:
    """A stand-in for GOG with one account. Tests change what it owns and how it answers."""

    PAGE = 2

    def __init__(self) -> None:
        self.code = "gog-code_1"
        self.refresh_token = ""
        self.access_token = ""
        self.products: list[dict[str, Any]] = []
        self.total: int | None = None
        """Replaces the real total."""
        self.stats: list[dict[str, Any]] = []
        self.box_art: dict[str, str] = {}
        self.failing: dict[str, int] = {}
        """Error codes to answer with, by a part of the path."""
        self._tokens = 0

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        """Answer the server."""
        path, query = request.url.path, request.url.params
        for part, status in self.failing.items():
            if part in path:
                return httpx2.Response(status, json={})
        if path.startswith("/v2/games/"):
            address = self.box_art.get(path.rsplit("/", 1)[1])
            links = {"boxArtImage": {"href": address}} if address else {}
            return httpx2.Response(200 if address else 404, json={"_links": links})
        if path == "/token":
            return self._token(dict(query))
        if request.headers["Authorization"] != f"Bearer {self.access_token}":
            return httpx2.Response(302, headers={"Location": "/en##openlogin"})
        if path == "/userData.json":
            return httpx2.Response(200, json={"username": "eric/gog"})
        number = int(query["page"])
        if path.endswith("/games/stats"):
            assert request.url.raw_path.startswith(b"/u/eric%2Fgog/")
            items, pages = self._page(self.stats, number)
            return httpx2.Response(200, json={"pages": pages, "_embedded": {"items": items}})
        assert query["mediaType"] == "1"
        items, pages = self._page(self.products, number)
        total = len(self.products) if self.total is None else self.total
        page = {"products": items, "totalPages": pages, "totalProducts": total}
        return httpx2.Response(200, json=page)

    def _page(self, entries: list[dict[str, Any]], number: int) -> tuple[list[dict[str, Any]], int]:
        start = (number - 1) * self.PAGE
        return entries[start : start + self.PAGE], -(-len(entries) // self.PAGE)

    def _token(self, query: dict[str, str]) -> httpx2.Response:
        by_code = query["grant_type"] == "authorization_code" and query["code"] == self.code
        by_renewal = self.refresh_token and query.get("refresh_token") == self.refresh_token
        if not by_code and not by_renewal:
            return httpx2.Response(400, json={"error": "invalid_grant"})
        if by_code:
            self.code = "used"
        self._tokens += 1
        self.access_token = f"gog-access-{self._tokens}"
        self.refresh_token = f"gog-refresh-{self._tokens}"
        answer = {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "user_id": "4711",
        }
        return httpx2.Response(200, json=answer)


@pytest.fixture
def gog() -> FakeGog:
    """GOG, as the server sees it."""
    return FakeGog()


class FakeIgdb:
    """A stand-in for Twitch's sign-in and IGDB. Tests change what it knows."""

    def __init__(self) -> None:
        self.games: dict[int, dict[str, Any]] = {}
        self.external: list[tuple[int, str, int]] = []
        """A store's number, its ID for a game, and the game."""
        self.secret = "igdbsecret"
        self.token = ""
        self.queries: list[str] = []
        self.searched: list[str] = []
        self.images: dict[str, bytes] = {}
        self.fetched: list[str] = []
        self.image_status = 200
        self.status = 200
        self.refuses = ""
        """Answers questions with this text in them like one it doesn't understand."""
        self._tokens = 0

    def add(self, number: int, name: str, *external: tuple[int, str], **more: object) -> None:
        """Add a game and the stores that sell it."""
        sold = [{"id": 1, "external_game_source": source} for source, _ in external]
        self.games[number] = {"id": number, "name": name, "external_games": sold, **more}
        self.external += [(source, uid, number) for source, uid in external]

    @staticmethod
    def _words(game: dict[str, Any]) -> set[str]:
        others = [other["name"] for other in game.get("alternative_names", [])]
        return set(re.findall(r"\w+", " ".join([game["name"], *others]).lower()))

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        """Answer the server."""
        body = request.content.decode()
        if request.url.host == "images.igdb.com":
            image_id = request.url.path.rsplit("/", 1)[1].removesuffix(".jpg")
            self.fetched.append(image_id)
            if self.image_status != 200:
                return httpx2.Response(self.image_status)
            image = self.images.get(image_id)
            return httpx2.Response(200, content=image) if image else httpx2.Response(404)
        if request.url.path == "/oauth2/token":
            if dict(parse_qsl(body))["client_secret"] != self.secret:
                return httpx2.Response(403, json={"message": "invalid client secret"})
            self._tokens += 1
            self.token = f"token{self._tokens}"
            return httpx2.Response(200, json={"access_token": self.token, "expires_in": 5000000})
        if request.headers["Authorization"] != f"Bearer {self.token}":
            return httpx2.Response(401, json={})
        self.queries.append(body)
        if self.status != 200:
            return httpx2.Response(self.status, json={})
        if self.refuses and self.refuses in body:
            return httpx2.Response(400, json=[{"title": "Syntax Error"}])
        if request.url.path == "/v4/external_games":
            source = int(re.findall(r"external_game_source = (\d+)", body)[0])
            uids = re.findall(r'"([^"]*)"', body)
            found = [
                {"id": 1, "uid": uid, "game": self.games[number]}
                for at, uid, number in self.external
                if at == source and uid in uids
            ]
            return httpx2.Response(200, json=found)
        if searched := re.match('search "([^"]*)"', body):
            self.searched.append(searched[1])
            words = set(re.findall(r"\w+", searched[1].lower()))
            return httpx2.Response(
                200, json=[game for game in self.games.values() if words & self._words(game)]
            )
        names = {name.lower() for name in re.findall(r'name ~ "([^"]*)"', body)}
        matching = [game for game in self.games.values() if game["name"].lower() in names]
        return httpx2.Response(200, json=matching)


@pytest.fixture
def igdb() -> FakeIgdb:
    """IGDB, as the server sees it."""
    return FakeIgdb()


class FakePictures:
    """A stand-in for the servers that hold the stores' pictures."""

    HOSTS = ("shared.steamstatic.com", "images.gog-statics.com", "cdn1.epicgames.com")

    def __init__(self) -> None:
        self.images: dict[str, bytes] = {}
        """By a part of the address."""
        self.fetched: list[str] = []
        self.failing: dict[str, int] = {}
        """Error codes to answer with, by a part of the address."""

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        """Answer the server."""
        address = str(request.url)
        self.fetched.append(address)
        for part, status in self.failing.items():
            if part in address:
                return httpx2.Response(status)
        for part, image in self.images.items():
            if part in address:
                return httpx2.Response(200, content=image)
        return httpx2.Response(404)


@pytest.fixture
def pictures() -> FakePictures:
    """The stores' pictures, as the server sees them."""
    return FakePictures()


@pytest.fixture
def server(
    empty_database: Settings,
    steam: FakeSteam,
    epic: FakeEpic,
    gog: FakeGog,
    igdb: FakeIgdb,
    pictures: FakePictures,
) -> Iterator[TestClient]:
    """A new server without accounts, seen from a browser."""
    settings = empty_database.model_copy(update={"secret_key": SecretStr(SECRET_KEY)})

    def handle(request: httpx2.Request) -> httpx2.Response:
        if request.url.host in FakePictures.HOSTS:
            return pictures.handle(request)
        match request.url.host.split(".")[-2]:
            case "epicgames":
                return epic.handle(request)
            case "gog":
                return gog.handle(request)
            case "twitch" | "igdb":
                return igdb.handle(request)
            case _:
                return steam.handle(request)

    app = create_app(settings, httpx2.MockTransport(handle))
    with TestClient(app, headers={CSRF_HEADER: "1"}) as client:
        wait_until_ready(client)
        yield client


@pytest.fixture
def admin(server: TestClient) -> TestClient:
    """The same server, set up, with its admin "Eric" signed in."""
    body = {
        "code": server.app.state.setup_code,  # type: ignore[attr-defined]
        "username": "Eric",
        "password": PASSWORD,
    }
    assert server.post("/api/v1/auth/setup", json=body).status_code == 201
    return server


@pytest.fixture
def browser(server: TestClient) -> Callable[[], TestClient]:
    """Open another browser, with its own cookies, on the same server."""

    # Not entered with "with": that would start the server a second time.
    def open_browser() -> TestClient:
        client = TestClient(server.app, headers={CSRF_HEADER: "1"})
        client.portal = server.portal  # the event loop that the database connections belong to
        return client

    return open_browser


@pytest.fixture
def sam(admin: TestClient, browser: Callable[[], TestClient]) -> TestClient:
    """A member, signed in on another browser."""
    body = {"username": "sam", "password": PASSWORD}
    assert admin.post("/api/v1/users", json={**body, "role": "member"}).status_code == 201
    client = browser()
    assert client.post("/api/v1/auth/login", json=body).status_code == 200
    return client


class Stores:
    """The admin's three accounts."""

    def __init__(self, client: TestClient, steam: FakeSteam, epic: FakeEpic, gog: FakeGog) -> None:
        self.client, self.fakes = client, (steam, epic, gog)
        self._ids = itertools.count(1)

    def own(self, store: str, *titles: str) -> None:
        """Buy games."""
        steam, epic, gog = self.fakes
        for title in titles:
            number = next(self._ids)
            match store:
                case "steam":
                    games = steam.libraries.setdefault(ERIC_ON_STEAM, [])
                    games.append({"appid": number, "name": title, "playtime_forever": 1})
                case "epic":
                    epic.own(f"item{number}", title)
                case "gog":
                    gog.products.append({"id": number, "title": title})

    def sync(self, *stores: str) -> None:
        """Sync stores one after the other, connecting them first if needed."""
        for store in stores:
            accounts = self.client.get("/api/v1/stores").json()["accounts"]
            account = next((found for found in accounts if found["store"] == store), None)
            if account:
                path = f"/api/v1/stores/accounts/{account['id']}/sync"
                assert self.client.post(path).status_code == 202
            elif store == "steam":
                self._connect_steam()
            else:
                pasted = {"epic": self.fakes[1].code, "gog": self.fakes[2].code}[store]
                path = f"/api/v1/stores/{store}/connect"
                assert self.client.post(path, json={"pasted": pasted}).status_code == 202
            wait_for_syncs(self.client)
        for account in self.client.get("/api/v1/stores").json()["accounts"]:
            assert account["sync_error"] is None

    def _connect_steam(self) -> None:
        self.client.put("/api/v1/settings/steam-key", json={"key": STEAM_KEY})
        origin = {"Origin": "http://testserver"}
        url = self.client.post("/api/v1/stores/steam/sign-in", headers=origin).json()["url"]
        self.client.get(self.fakes[0].sign_in(url, ERIC_ON_STEAM), follow_redirects=False)

    def games(self) -> list[dict[str, Any]]:
        """Return the library."""
        games: list[dict[str, Any]] = self.client.get("/api/v1/library").json()
        return games

    def groups(self) -> list[list[str]]:
        """Return the stores of each game, in the library's order."""
        return [[entry["store"] for entry in game["entries"]] for game in self.games()]


@pytest.fixture
def stores(admin: TestClient, steam: FakeSteam, epic: FakeEpic, gog: FakeGog) -> Stores:
    return Stores(admin, steam, epic, gog)
