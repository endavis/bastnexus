"""A PostgreSQL database and a running server for the tests that need them."""

from __future__ import annotations

import asyncio
import os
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
        self.answer: Callable[[], httpx2.Response] | None = None
        """Replaces the answer to every request for a library."""
        self.genuine: set[str] = set()

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        """Answer the server."""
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
        self.failing: dict[str, int] = {}
        """Error codes to answer with, by a part of the path."""
        self._tokens = 0

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        """Answer the server."""
        path, query = request.url.path, request.url.params
        for part, status in self.failing.items():
            if part in path:
                return httpx2.Response(status, json={})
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


@pytest.fixture
def server(
    empty_database: Settings, steam: FakeSteam, epic: FakeEpic, gog: FakeGog
) -> Iterator[TestClient]:
    """A new server without accounts, seen from a browser."""
    settings = empty_database.model_copy(update={"secret_key": SecretStr(SECRET_KEY)})

    def handle(request: httpx2.Request) -> httpx2.Response:
        match request.url.host.split(".")[-2]:
            case "epicgames":
                return epic.handle(request)
            case "gog":
                return gog.handle(request)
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
