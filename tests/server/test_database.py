"""The migrations, and starting before the database does."""

from __future__ import annotations

from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine

from bastnexus.server import app as app_module
from bastnexus.server.app import create_app
from bastnexus.server.database import migrate
from bastnexus.server.models import Base
from bastnexus.server.settings import Settings

from .conftest import wait_until_ready


def test_migrations_make_the_tables_the_models_describe(database: Settings) -> None:
    engine = create_engine(database.database_url)
    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()

    assert differences == []


def test_server_starts_again_on_a_database_it_already_set_up(database: Settings) -> None:
    with TestClient(create_app(database)) as client:
        wait_until_ready(client)


@pytest.mark.parametrize(
    "error", [OperationalError("", None, Exception("starting up")), RuntimeError("bad migration")]
)
def test_server_keeps_trying(
    empty_database: Settings, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    attempts: list[Any] = []

    async def fails_once(engine: AsyncEngine) -> None:
        attempts.append(engine)
        if len(attempts) == 1:
            raise error
        await migrate(engine)

    monkeypatch.setattr(app_module, "migrate", fails_once)
    with TestClient(create_app(empty_database)) as client:
        early = client.get("/api/v1/auth/session")
        assert early.status_code == 503
        assert client.get("/api/v1/health/ready").json() == {"detail": "The database is not ready"}
        wait_until_ready(client)
        assert client.get("/api/v1/auth/session").status_code == 200

    assert len(attempts) == 2
