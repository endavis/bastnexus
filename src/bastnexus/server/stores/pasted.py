"""The stores where the user signs in on the store's site and pastes back what it shows."""

from __future__ import annotations

from typing import Protocol

from httpx2 import AsyncClient

from bastnexus.server.models import Store
from bastnexus.server.stores import Session, epic, gog


class PastedSignIn(Protocol):
    """What the module of such a store offers."""

    NAME: str
    WHAT_TO_COPY: str
    SIGN_IN_URL: str

    def find_code(self, pasted: str) -> str | None:
        """Find the code in what the user copied."""

    async def sign_in(self, http: AsyncClient, code: str) -> Session:
        """Use a code. Raises ``SignedOutError`` when the store refuses it."""

    async def renew(self, http: AsyncClient, refresh_token: str) -> Session:
        """Get new tokens. Raises ``SignedOutError`` when the store refuses the old one."""

    async def sign_out(self, http: AsyncClient, access_token: str) -> None:
        """End the session at the store, if it has a way to do that."""


STORES: dict[Store, PastedSignIn] = {Store.EPIC: epic, Store.GOG: gog}
