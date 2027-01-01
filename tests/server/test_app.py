"""The health endpoints and the web UI."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bastnexus.server.app import create_app
from bastnexus.server.settings import Settings, load_settings

needs_database = pytest.mark.skipif(
    "BASTNEXUS_DATABASE_HOST" not in os.environ, reason="BASTNEXUS_DATABASE_HOST is not set"
)


@pytest.fixture
def web_dir(tmp_path: Path) -> Path:
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("// app", encoding="utf-8")
    (tmp_path / "index.html").write_text("<title>BastNexus</title>", encoding="utf-8")
    return tmp_path


@pytest.fixture
def client(web_dir: Path) -> Iterator[TestClient]:
    """A server whose database does not exist: nothing listens on port 1."""
    settings = Settings(database_host="127.0.0.1", database_port=1, web_dir=web_dir)
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_live_does_not_need_the_database(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# psycopg's async mode does not run on the Windows default event loop, and the
# server is only supported on Linux.
@pytest.mark.skipif(sys.platform == "win32", reason="the server runs on Linux")
def test_ready_fails_without_the_database_and_hides_why(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json() == {"detail": "The database cannot be reached"}


@needs_database
def test_ready_with_the_database() -> None:
    with TestClient(create_app(load_settings())) as client:
        assert client.get("/api/v1/health/ready").status_code == 200


@pytest.mark.parametrize("path", ["/", "/games/42"])
def test_pages_get_the_web_ui_uncached(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert "BastNexus" in response.text
    assert response.headers["cache-control"] == "no-cache"


def test_assets_are_served_and_missing_ones_are_not_pages(client: TestClient) -> None:
    assert client.get("/assets/app.js").text == "// app"
    assert client.get("/assets/missing.js").status_code == 404


def test_unknown_api_paths_are_not_pages(client: TestClient) -> None:
    assert client.get("/api/v1/missing").status_code == 404


def test_paths_cannot_leave_the_web_directory(client: TestClient, web_dir: Path) -> None:
    (web_dir.parent / "secret.txt").write_text("secret", encoding="utf-8")

    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/%2e%2e/%2e%2e/secret.txt"):
        assert "secret" not in client.get(path).text
