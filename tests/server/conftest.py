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


@pytest.fixture
def steam() -> FakeSteam:
    """Steam, as the server sees it."""
    return FakeSteam()


@pytest.fixture
def server(empty_database: Settings, steam: FakeSteam) -> Iterator[TestClient]:
    """A new server without accounts, seen from a browser."""
    settings = empty_database.model_copy(update={"secret_key": SecretStr(SECRET_KEY)})
    app = create_app(settings, httpx2.MockTransport(steam.handle))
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
