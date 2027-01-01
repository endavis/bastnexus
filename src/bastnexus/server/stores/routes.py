"""Connecting, syncing and disconnecting a user's store accounts."""

from __future__ import annotations

import re
import secrets
import time
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bastnexus.server.database import Database
from bastnexus.server.models import Store, StoreAccount, StoreCopy
from bastnexus.server.server_settings import steam_key
from bastnexus.server.sessions import CurrentSession, MaybeSession
from bastnexus.server.stores import StoreError, steam
from bastnexus.server.stores.sync import save_library

router = APIRouter(prefix="/stores", tags=["stores"])

_ORIGIN = re.compile(r"https?://[A-Za-z0-9.\-]+(:[0-9]+)?|https?://\[[0-9A-Fa-f:.]+\](:[0-9]+)?")
_NO_KEY = "An admin has to set up Steam first"


@dataclass(frozen=True)
class _SignIn:
    state: str
    return_to: str
    expires: float


class PendingSignIns:
    """Users who were sent to a store and are not back yet.

    Each can be finished once, by the same user, within ``LIFETIME`` seconds. That stops
    somebody from reusing an answer, or from giving another user their own store account.
    Kept in memory: after a restart, the user just starts again.
    """

    LIFETIME = 900.0

    def __init__(self) -> None:
        self._by_user: dict[UUID, _SignIn] = {}

    def start(self, user_id: UUID, callback: str) -> str:
        """Return the address to come back to."""
        state = secrets.token_urlsafe(32)
        return_to = f"{callback}?{urlencode({'state': state})}"
        self._by_user[user_id] = _SignIn(state, return_to, time.monotonic() + self.LIFETIME)
        return return_to

    def finish(self, user_id: UUID, state: str) -> str | None:
        """Return that address again if *state* fits, and forget the sign-in."""
        pending = self._by_user.get(user_id)
        if pending is None or not secrets.compare_digest(pending.state.encode(), state.encode()):
            return None
        del self._by_user[user_id]
        return pending.return_to if pending.expires > time.monotonic() else None


class AccountInfo(BaseModel):
    """A connected store account."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    store: Store
    name: str
    is_private: bool
    synced_at: datetime | None
    sync_error: str | None
    games: int


class StoresInfo(BaseModel):
    """A user's store accounts."""

    steam_ready: bool
    accounts: list[AccountInfo]


class SignInStart(BaseModel):
    """Where to send the browser."""

    url: str


class AccountChange(BaseModel):
    """Changes to a store account."""

    is_private: bool


async def _info(database: AsyncSession, account: StoreAccount) -> AccountInfo:
    games = await database.scalar(
        select(func.count()).where(
            StoreCopy.account_id == account.id, StoreCopy.removed_at.is_(None)
        )
    )
    fields = AccountInfo.model_fields.keys() - {"games"}
    return AccountInfo(games=games or 0, **{name: getattr(account, name) for name in fields})


async def _find(database: AsyncSession, user_id: UUID, account_id: UUID) -> StoreAccount:
    account = await database.get(StoreAccount, account_id)
    if account is None or account.user_id != user_id:
        raise HTTPException(404, "No such store account")
    return account


async def _sync(request: Request, database: AsyncSession, account: StoreAccount) -> None:
    """Sync *account*, or save why that failed."""
    http = request.app.state.http
    account_id = account.id
    try:
        key = await steam_key(request.app.state.cipher, database)
        # Ends the transaction, so that a slow store doesn't keep a database connection busy.
        await database.commit()
        if key is None:
            raise StoreError(_NO_KEY)
        await save_library(
            database, account, await steam.owned_games(http, key, account.external_id)
        )
    except StoreError as error:
        await database.rollback()
        await database.execute(
            update(StoreAccount).where(StoreAccount.id == account_id).values(sync_error=str(error))
        )
    await database.commit()


@router.get("")
async def list_accounts(
    request: Request, session: CurrentSession, database: Database
) -> StoresInfo:
    """List your own store accounts."""
    accounts = await database.scalars(
        select(StoreAccount)
        .where(StoreAccount.user_id == session.user_id)
        .order_by(StoreAccount.store, StoreAccount.name)
    )
    return StoresInfo(
        steam_ready=await steam_key(request.app.state.cipher, database) is not None,
        accounts=[await _info(database, account) for account in accounts.all()],
    )


@router.post("/steam/sign-in")
async def start_steam_sign_in(
    request: Request, session: CurrentSession, database: Database
) -> SignInStart:
    """Begin connecting a Steam account."""
    if await steam_key(request.app.state.cipher, database) is None:
        raise HTTPException(409, _NO_KEY)
    # The address in the user's browser, which a proxy may hide from us in the other headers.
    origin = request.headers.get("Origin", "")
    if not _ORIGIN.fullmatch(origin):
        raise HTTPException(400, "Connect Steam from the web page")
    callback = f"{origin}{request.app.url_path_for('finish_steam_sign_in')}"
    return_to = request.app.state.sign_ins.start(session.user_id, callback)
    return SignInStart(url=steam.sign_in_url(origin, return_to))


@router.get("/steam/callback", include_in_schema=False)
async def finish_steam_sign_in(
    request: Request, session: MaybeSession, database: Database, state: str = ""
) -> RedirectResponse:
    """Steam sends the browser here. Connects the account, syncs it and shows the page."""

    def back(result: str) -> RedirectResponse:
        return RedirectResponse(f"/?{urlencode({'steam': result})}", 303)

    if session is None:
        return back("signed-out")
    return_to = request.app.state.sign_ins.finish(session.user_id, state)
    if return_to is None:
        return back("expired")
    if request.query_params.get("openid.mode") == "cancel":
        return back("cancelled")
    http = request.app.state.http
    key = await steam_key(request.app.state.cipher, database)
    await database.commit()
    if key is None:
        return back("failed")
    try:
        steam_id = await steam.verify_sign_in(http, request.query_params, return_to)
        name = await steam.profile_name(http, key, steam_id)
    except StoreError:
        return back("failed")
    await database.execute(
        insert(StoreAccount)
        .values(user_id=session.user_id, store=Store.STEAM, external_id=steam_id, name=name)
        .on_conflict_do_nothing(index_elements=["store", "external_id"])
    )
    await database.commit()
    account = (
        await database.scalars(
            select(StoreAccount).where(
                StoreAccount.store == Store.STEAM, StoreAccount.external_id == steam_id
            )
        )
    ).one()
    if account.user_id != session.user_id:
        return back("taken")
    account.name = name
    await _sync(request, database, account)
    return back("connected")


@router.post("/accounts/{account_id}/sync")
async def sync_account(
    account_id: UUID, request: Request, session: CurrentSession, database: Database
) -> AccountInfo:
    """Sync now. A failure is reported in ``sync_error`` and leaves the library as it was."""
    user_id = session.user_id
    await _sync(request, database, await _find(database, user_id, account_id))
    database.expunge_all()  # read it again: it has changed, or may even be gone
    return await _info(database, await _find(database, user_id, account_id))


@router.patch("/accounts/{account_id}")
async def change_account(
    account_id: UUID, body: AccountChange, session: CurrentSession, database: Database
) -> AccountInfo:
    """Hide the account's games from everyone else, or show them."""
    account = await _find(database, session.user_id, account_id)
    account.is_private = body.is_private
    await database.commit()
    return await _info(database, account)


@router.delete("/accounts/{account_id}", status_code=204)
async def disconnect_account(account_id: UUID, session: CurrentSession, database: Database) -> None:
    """Disconnect the account and remove its games from the library."""
    await database.delete(await _find(database, session.user_id, account_id))
    await database.commit()
