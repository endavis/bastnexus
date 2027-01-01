"""Encrypting secrets, and the key that does it."""

from __future__ import annotations

import pytest
from click.testing import CliRunner
from pydantic import ValidationError

from bastnexus.cli import main
from bastnexus.server.encryption import Cipher, WrongKeyError
from bastnexus.server.settings import Settings


def test_only_the_same_key_and_purpose_can_read_a_secret() -> None:
    cipher = Cipher(b"k" * 32)
    encrypted = cipher.encrypt("s3cret", "steam-key")

    assert b"s3cret" not in encrypted
    assert cipher.encrypt("s3cret", "steam-key") != encrypted
    assert cipher.decrypt(encrypted, "steam-key") == "s3cret"
    for wrong_cipher, purpose, data in (
        (Cipher(b"x" * 32), "steam-key", encrypted),
        (cipher, "other", encrypted),
        (cipher, "steam-key", encrypted[:-1] + bytes([encrypted[-1] ^ 1])),
    ):
        with pytest.raises(WrongKeyError):
            wrong_cipher.decrypt(data, purpose)


def test_a_generated_key_is_accepted_and_new_each_time(monkeypatch: pytest.MonkeyPatch) -> None:
    keys = [CliRunner().invoke(main, ["generate-key"]).output.strip() for _ in range(2)]
    monkeypatch.setenv("BASTNEXUS_SECRET_KEY", keys[0])

    key = Settings().encryption_key

    assert key is not None
    assert len(key) == 32
    assert keys[0] != keys[1]
    assert keys[0] not in repr(Settings())


@pytest.mark.parametrize("value", ["hunter2", "aHVudGVyMg==", "schlüssel"])
def test_a_bad_key_stops_the_server_without_showing_it(
    value: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BASTNEXUS_SECRET_KEY", value)

    with pytest.raises(ValidationError, match="generate-key") as error:
        Settings()

    assert value not in str(error.value)


def test_the_key_is_optional(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BASTNEXUS_SECRET_KEY", "")

    assert Settings().encryption_key is None
