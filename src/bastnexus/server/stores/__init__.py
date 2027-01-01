"""Game stores: connecting accounts and syncing what they own."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


class StoreError(Exception):
    """A store problem, in words for the user. Never holds a key, token or address."""


class KeyRefusedError(StoreError):
    """The store does not accept the server's key."""


class SignedOutError(StoreError):
    """The store no longer accepts the user's sign-in."""


@dataclass(frozen=True)
class Session:
    """A user's sign-in at a store."""

    access_token: str
    refresh_token: str
    account_id: str
    name: str = ""
    """What the store calls the user. Only filled in when they sign in."""


def clean_text(value: object) -> str:
    """Make *value* safe to store: PostgreSQL has no zero bytes in its texts."""
    return str(value or "").replace("\0", "").strip()


@dataclass(frozen=True)
class OwnedGame:
    """A game in someone's library, as the store describes it."""

    store_id: str
    title: str
    minutes_played: int | None
    last_played_at: datetime | None
