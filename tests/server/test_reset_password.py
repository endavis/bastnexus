"""``bastnexus reset-password``, the way back in when no admin can sign in."""

from __future__ import annotations

import pytest
from click.testing import CliRunner, Result
from fastapi.testclient import TestClient

from bastnexus.cli import main
from bastnexus.server.settings import Settings

from .test_accounts import sign_in, who

NEW = "a whole new one"


def run(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    username: str,
    typed: str = f"{NEW}\n{NEW}\n",
) -> Result:
    monkeypatch.setattr("bastnexus.server.settings.load_settings", lambda: settings)
    return CliRunner().invoke(main, ["reset-password", username], input=typed)


def test_reset(
    admin: TestClient, empty_database: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = run(monkeypatch, empty_database, "eric")

    assert result.exit_code == 0, result.output
    assert NEW not in result.output
    assert who(admin) is None
    assert sign_in(admin, password=NEW) == 200


def test_unknown_user(
    admin: TestClient, empty_database: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = run(monkeypatch, empty_database, "nobody")

    assert result.exit_code == 1
    assert "no user named nobody" in result.output


def test_short_password(monkeypatch: pytest.MonkeyPatch) -> None:
    result = run(monkeypatch, Settings(), "eric", "short\nshort\n")

    assert result.exit_code == 1
    assert "10 to 256 characters" in result.output


def test_no_database(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(database_host="127.0.0.1", database_port=1)

    result = run(monkeypatch, settings, "eric")

    assert result.exit_code == 1
    assert "database cannot be reached" in result.output
