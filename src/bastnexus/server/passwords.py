"""Hashing passwords, and slowing down people who guess them."""

from __future__ import annotations

import time
from typing import Annotated

from anyio import CapacityLimiter, to_thread
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from pydantic import Field, SecretStr

MIN_LENGTH = 10
MAX_LENGTH = 256

NewPassword = Annotated[SecretStr, Field(min_length=MIN_LENGTH, max_length=MAX_LENGTH)]

_hasher = PasswordHasher()
# Each hash needs 64 MiB, so many sign-ins at once must wait instead of filling the memory.
_limiter = CapacityLimiter(2)
# Checked when a username doesn't exist, so that answer takes as long as a wrong password.
_NOBODY = _hasher.hash("nobody")


def hash_now(password: SecretStr) -> str:
    """Hash *password*, blocking the caller for a moment."""
    return _hasher.hash(password.get_secret_value())


async def hash_password(password: SecretStr) -> str:
    """Hash *password* without blocking other requests."""
    return await to_thread.run_sync(hash_now, password, limiter=_limiter)


async def verify_password(password_hash: str | None, password: SecretStr) -> bool:
    """Check *password*. Takes as long when there is no hash to check, and then fails."""

    def verify() -> bool:
        try:
            return _hasher.verify(password_hash or _NOBODY, password.get_secret_value())
        except VerificationError:
            return False

    return await to_thread.run_sync(verify, limiter=_limiter) and password_hash is not None


class Throttle:
    """Refuses more than ``LIMIT`` attempts per name in ``WINDOW`` seconds.

    Kept in memory: there is only ever one server, and a restart may forget the attempts.
    """

    LIMIT = 10
    WINDOW = 300.0

    def __init__(self) -> None:
        self._attempts: dict[str, list[float]] = {}

    def attempt(self, name: str) -> bool:
        """Count an attempt, before its result is known, and say whether it is allowed."""
        oldest = time.monotonic() - self.WINDOW
        recent = {
            key: kept
            for key, times in self._attempts.items()
            if (kept := [moment for moment in times if moment > oldest])
        }
        self._attempts = recent
        times = recent.setdefault(name, [])
        if len(times) >= self.LIMIT:
            return False
        times.append(time.monotonic())
        return True

    def succeeded(self, name: str) -> None:
        """Forget the attempts for *name*."""
        self._attempts.pop(name, None)
