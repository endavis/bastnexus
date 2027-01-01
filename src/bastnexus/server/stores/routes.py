"""Connecting, syncing and disconnecting a user's store accounts."""

from __future__ import annotations

import re
import secrets
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated
from urllib.parse import urlencode
from uuid import UUID, uuid7

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bastnexus.server.database import Database
from bastnexus.server.models import Store, StoreAccount, StoreCopy
from bastnexus.server.server_settings import NO_STEAM_KEY, steam_key
from bastnexus.server.sessions import CurrentSession, MaybeSession
from bastnexus.server.stores import SignedOutError, StoreError, pasted, steam
from bastnexus.server.stores.background import BackgroundSyncs

router = APIRouter(prefix="/stores", tags=["stores"])

_ORIGIN = re.compile(r"https?://[A-Za-z0-9.\-]+(:[0-9]+)?|https?://\[[0-9A-Fa-f:.]+\](:[0-9]+)?")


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
    is_syncing: bool
    games: int


class StoresInfo(BaseModel):
    """A user's store accounts."""

    steam_ready: bool
    sign_in_urls: dict[Store, str]
    """Where to sign in and copy the result, for the stores that need that. Empty if the
    server can't store it."""
    accounts: list[AccountInfo]


class SignInStart(BaseModel):
    """Where to send the browser."""

    url: str


class PastedCode(BaseModel):
    """What the user copied after signing in at a store."""

    pasted: Annotated[str, Field(max_length=5000)]


class AccountChange(BaseModel):
    """Changes to a store account."""

    is_private: bool


async def _info(
    database: AsyncSession, account: StoreAccount, syncing: frozenset[UUID]
) -> AccountInfo:
    games = await database.scalar(
        select(func.count()).where(
            StoreCopy.account_id == account.id, StoreCopy.removed_at.is_(None)
        )
    )
    fields = AccountInfo.model_fields.keys() - {"games", "is_syncing"}
    return AccountInfo(
        games=games or 0,
        is_syncing=account.id in syncing,
        **{name: getattr(account, name) for name in fields},
    )


async def _find(database: AsyncSession, user_id: UUID, account_id: UUID) -> StoreAccount:
    account = await database.get(StoreAccount, account_id)
    if account is None or account.user_id != user_id:
        raise HTTPException(404, "No such store account")
    return account


@router.get("")
async def list_accounts(
    request: Request, session: CurrentSession, database: Database
) -> StoresInfo:
    """List your own store accounts."""
    syncs: BackgroundSyncs = request.app.state.syncs
    syncing = syncs.running()
    accounts = await database.scalars(
        select(StoreAccount)
        .where(StoreAccount.user_id == session.user_id)
        .order_by(StoreAccount.store, StoreAccount.name)
    )
    return StoresInfo(
        steam_ready=await steam_key(request.app.state.cipher, database) is not None,
        sign_in_urls={store: module.SIGN_IN_URL for store, module in pasted.STORES.items()}
        if request.app.state.cipher
        else {},
        accounts=[await _info(database, account, syncing) for account in accounts.all()],
    )


@router.post("/steam/sign-in")
async def start_steam_sign_in(
    request: Request, session: CurrentSession, database: Database
) -> SignInStart:
    """Begin connecting a Steam account."""
    if await steam_key(request.app.state.cipher, database) is None:
        raise HTTPException(409, NO_STEAM_KEY)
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
    """Steam sends the browser here. Connects the account, starts a sync and shows the page."""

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
    await database.commit()
    request.app.state.syncs.start(account.id)
    return back("connected")


@router.post("/{store}/connect", status_code=202)
async def connect_pasted(
    store: Store,
    request: Request,
    body: PastedCode,
    session: CurrentSession,
    database: Database,
) -> AccountInfo:
    """Connect an Epic or GOG account, or renew its sign-in, and start a sync."""
    module = pasted.STORES.get(store)
    if module is None:
        raise HTTPException(404, "This store is connected in another way")
    syncs: BackgroundSyncs = request.app.state.syncs
    http = request.app.state.http
    if syncs.cipher is None:
        raise HTTPException(409, "BASTNEXUS_SECRET_KEY is not set on the server")
    code = module.find_code(body.pasted)
    if code is None:
        raise HTTPException(422, f"No code found. Copy {module.WHAT_TO_COPY}")
    await database.commit()
    try:
        signed_in = await module.sign_in(http, code)
    except SignedOutError:
        raise HTTPException(
            422, f"{module.NAME} does not accept this code. Each works once, for a few minutes"
        ) from None
    except StoreError as error:
        raise HTTPException(502, str(error)) from None
    this = (StoreAccount.store == store) & (StoreAccount.external_id == signed_in.account_id)
    await database.execute(
        insert(StoreAccount)
        .values(
            id=uuid7(),
            user_id=session.user_id,
            store=store,
            external_id=signed_in.account_id,
            name=signed_in.name,
        )
        .on_conflict_do_nothing(index_elements=["store", "external_id"])
    )
    await database.commit()
    account = (await database.scalars(select(StoreAccount).where(this))).one()
    if account.user_id != session.user_id:
        await module.sign_out(http, signed_in.access_token)
        raise HTTPException(
            409, f"Another user here has already connected that {module.NAME} account"
        )
    await syncs.cancel(account.id)  # it could save the old sign-in over the new one
    account.name = signed_in.name
    account.credentials = syncs.encrypt(account.id, signed_in.refresh_token)
    await database.commit()
    syncs.start(account.id)
    return await _info(database, account, frozenset({account.id}))


@router.post("/accounts/{account_id}/sync", status_code=202)
async def sync_account(
    account_id: UUID, request: Request, session: CurrentSession, database: Database
) -> AccountInfo:
    """Start a sync. ``is_syncing`` becomes false when it ends, and ``sync_error`` says how."""
    account = await _find(database, session.user_id, account_id)
    syncs: BackgroundSyncs = request.app.state.syncs
    syncs.start(account.id)
    return await _info(database, account, frozenset({account.id}))


@router.patch("/accounts/{account_id}")
async def change_account(
    account_id: UUID,
    body: AccountChange,
    request: Request,
    session: CurrentSession,
    database: Database,
) -> AccountInfo:
    """Hide the account's games from everyone else, or show them."""
    syncs: BackgroundSyncs = request.app.state.syncs
    syncing = syncs.running()
    account = await _find(database, session.user_id, account_id)
    account.is_private = body.is_private
    await database.commit()
    return await _info(database, account, syncing)


@router.delete("/accounts/{account_id}", status_code=204)
async def disconnect_account(
    account_id: UUID, request: Request, session: CurrentSession, database: Database
) -> None:
    """Disconnect the account and remove its games from the library."""
    await _find(database, session.user_id, account_id)
    await database.commit()
    syncs: BackgroundSyncs = request.app.state.syncs
    await syncs.sign_out(account_id)
    await database.execute(delete(StoreAccount).where(StoreAccount.id == account_id))
    await database.commit()
