"""Hashing and the limit on attempts."""

from __future__ import annotations

import asyncio

import pytest
from pydantic import SecretStr

from bastnexus.server import passwords
from bastnexus.server.passwords import Throttle, hash_password, verify_password


def test_hash_and_verify() -> None:
    async def check() -> None:
        stored = await hash_password(SecretStr("right"))
        assert stored.startswith("$argon2id$")
        assert await verify_password(stored, SecretStr("right"))
        assert not await verify_password(stored, SecretStr("wrong"))

    asyncio.run(check())


def test_a_missing_user_never_matches() -> None:
    """Not even with the password behind the stand-in hash."""
    assert not asyncio.run(verify_password(None, SecretStr("nobody")))


def test_throttle_counts_per_name_and_forgets(monkeypatch: pytest.MonkeyPatch) -> None:
    now = 1000.0
    monkeypatch.setattr(passwords.time, "monotonic", lambda: now)
    throttle = Throttle()

    assert [throttle.attempt("eric") for _ in range(11)] == [True] * 10 + [False]
    assert throttle.attempt("sam")

    now += Throttle.WINDOW
    assert throttle.attempt("eric")
