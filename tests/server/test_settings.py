"""Settings come from the environment first, then from secret files."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from bastnexus.server.settings import load_settings


@pytest.fixture(autouse=True)
def _no_settings_from_outside(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.startswith("BASTNEXUS_"):
            monkeypatch.delenv(name)


def test_password_is_read_from_a_secret_file(tmp_path: Path) -> None:
    (tmp_path / "bastnexus_database_password").write_text("p@ss/word", encoding="utf-8")

    settings = load_settings(tmp_path)

    assert settings.database_url.password == "p@ss/word"
    assert "p@ss" not in repr(settings)
    assert "p@ss" not in str(settings.database_url)


def test_environment_wins_over_a_secret_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "bastnexus_database_password").write_text("from-file", encoding="utf-8")
    monkeypatch.setenv("BASTNEXUS_DATABASE_PASSWORD", "from-env")

    assert load_settings(tmp_path).database_url.password == "from-env"


def test_a_missing_secrets_directory_is_fine(tmp_path: Path) -> None:
    assert load_settings(tmp_path / "missing").database_url.password is None
