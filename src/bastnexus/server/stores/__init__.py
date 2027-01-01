"""Game stores: connecting accounts and syncing what they own."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


class StoreError(Exception):
    """A store problem, in words for the user. Never holds a key, token or address."""


class KeyRefusedError(StoreError):
    """The store does not accept the server's key."""


@dataclass(frozen=True)
class OwnedGame:
    """A game in someone's library, as the store describes it."""

    store_id: str
    title: str
    minutes_played: int
    last_played_at: datetime | None
