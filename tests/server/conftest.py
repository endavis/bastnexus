"""A PostgreSQL database and a running server for the tests that need them."""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Callable, Iterator

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from sqlalchemy.ext.asyncio import create_async_engine

from bastnexus.server.app import create_app
from bastnexus.server.database import migrate
from bastnexus.server.sessions import CSRF_HEADER
from bastnexus.server.settings import Settings, load_settings

PASSWORD = "correct horse battery"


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


@pytest.fixture
def server(empty_database: Settings) -> Iterator[TestClient]:
    """A new server without accounts, seen from a browser."""
    with TestClient(create_app(empty_database), headers={CSRF_HEADER: "1"}) as client:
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
