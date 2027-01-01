"""Running syncs in the background, on request and on a schedule."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from uuid import UUID

from httpx2 import AsyncClient
from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from bastnexus.server.encryption import Cipher, WrongKeyError
from bastnexus.server.matching import match_new
from bastnexus.server.models import Store, StoreAccount
from bastnexus.server.server_settings import NO_STEAM_KEY, steam_key
from bastnexus.server.stores import (
    OwnedGame,
    Session,
    StoreError,
    epic,
    epic_library,
    gog,
    pasted,
    steam,
)
from bastnexus.server.stores.sync import save_library

logger = logging.getLogger(__name__)

SYNC_EVERY = timedelta(hours=6)
RETRY_AFTER = timedelta(hours=1)
_CHECK_SECONDS = 60


def _purpose(account_id: UUID) -> str:
    """Tie stored credentials to their account."""
    return f"store-account:{account_id}"


class BackgroundSyncs:
    """The syncs of this server, at most one per account.

    Which ones are running is kept in memory, because there is only ever one server. An
    interrupted sync leaves ``sync_tried_at`` as it was, so it is due again after a restart.
    """

    def __init__(self, engine: AsyncEngine, http: AsyncClient, cipher: Cipher | None) -> None:
        self._engine = engine
        self._http = http
        self.cipher = cipher
        self._running: dict[UUID, asyncio.Task[None]] = {}

    def running(self) -> frozenset[UUID]:
        """Return the accounts that are syncing.

        Ask before reading their results from the database: the other way around, a sync
        that ends in between would look finished but show its old result.
        """
        return frozenset(self._running)

    def start(self, account_id: UUID) -> asyncio.Task[None]:
        """Sync an account, unless that is already happening."""
        task = self._running.get(account_id)
        if task is None:
            task = asyncio.create_task(self._sync(account_id))
            self._running[account_id] = task
            task.add_done_callback(lambda _: self._running.pop(account_id, None))
        return task

    async def run_schedule(self) -> None:
        """Keep syncing accounts when they are due."""
        while True:
            try:
                await self.sync_due()
            except (SQLAlchemyError, OSError) as error:
                logger.warning("Scheduled syncs could not be started: %s", error)
            await asyncio.sleep(_CHECK_SECONDS)

    async def sync_due(self) -> None:
        """Sync every account that is due, one after the other."""
        now = datetime.now(UTC)
        tried = StoreAccount.sync_tried_at
        due = or_(
            tried.is_(None),
            tried < now - SYNC_EVERY,
            and_(StoreAccount.sync_error.is_not(None), tried < now - RETRY_AFTER),
        )
        async with AsyncSession(self._engine) as database:
            await match_new(database)  # what an older version of BastNexus had saved
            await database.commit()
            found = await database.scalars(
                select(StoreAccount.id).where(due).order_by(tried.nulls_first())
            )
            account_ids = found.all()
        for account_id in account_ids:
            await self.start(account_id)

    async def stop(self) -> None:
        """Cancel what is running."""
        tasks = list(self._running.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _sync(self, account_id: UUID) -> None:
        """Sync an account and save how that went. Never raises."""
        try:
            try:
                await self._update_library(account_id)
                problem = None
            except StoreError as error:
                problem = str(error)
            except OperationalError, InterfaceError:
                raise  # the database is down, so nothing can be saved either
            except Exception:
                logger.exception("Syncing store account %s failed", account_id)
                problem = "Something unexpected went wrong. The server's log has the details"
            async with AsyncSession(self._engine) as database:
                await database.execute(
                    update(StoreAccount)
                    .where(StoreAccount.id == account_id)
                    .values(sync_error=problem, sync_tried_at=datetime.now(UTC))
                )
                await database.commit()
        except Exception:
            # The account stays due, so this is tried again.
            logger.exception("The result of syncing store account %s was not saved", account_id)

    async def _update_library(self, account_id: UUID) -> None:
        async with AsyncSession(self._engine, expire_on_commit=False) as database:
            account = await database.get(StoreAccount, account_id)
            if account is None:
                return
            match account.store:
                case Store.STEAM:
                    games = await self._steam_games(database, account)
                case Store.EPIC:
                    session = await self._renew(database, account)
                    games = await epic_library.owned_games(self._http, database, session)
                case Store.GOG:
                    session = await self._renew(database, account)
                    games = await gog.owned_games(self._http, session)
            await save_library(database, account, games)
            await database.commit()

    async def _steam_games(self, database: AsyncSession, account: StoreAccount) -> list[OwnedGame]:
        key = await steam_key(self.cipher, database)
        # Ends the transaction, so that a slow store doesn't keep a connection busy.
        await database.commit()
        if key is None:
            raise StoreError(NO_STEAM_KEY)
        return await steam.owned_games(self._http, key, account.external_id)

    def encrypt(self, account_id: UUID, refresh_token: str) -> bytes:
        """Encrypt what renews the sign-in of an account."""
        if self.cipher is None:
            raise StoreError("BASTNEXUS_SECRET_KEY is not set on the server")
        return self.cipher.encrypt(refresh_token, _purpose(account_id))

    async def _renew(self, database: AsyncSession, account: StoreAccount) -> Session:
        store = pasted.STORES[account.store]
        refresh_token = None
        if self.cipher and account.credentials:
            with suppress(WrongKeyError):
                refresh_token = self.cipher.decrypt(account.credentials, _purpose(account.id))
        await database.commit()
        if refresh_token is None:
            raise StoreError(f"The server's encryption key has changed. Connect {store.NAME} again")
        session = await store.renew(self._http, refresh_token)
        # Saved before anything else: the old one may not work again.
        account.credentials = self.encrypt(account.id, session.refresh_token)
        await database.commit()
        return session

    async def cancel(self, account_id: UUID) -> None:
        """Stop a sync, so that it can't change the account any more."""
        if task := self._running.get(account_id):
            task.cancel()
            await asyncio.wait([task])

    async def sign_out(self, account_id: UUID) -> None:
        """End the sign-in at the store, if that works, before the account is removed."""
        await self.cancel(account_id)
        async with AsyncSession(self._engine, expire_on_commit=False) as database:
            account = await database.get(StoreAccount, account_id)
            if account is None or account.store != Store.EPIC:
                return  # the others have nothing to end
            try:
                session = await self._renew(database, account)
            except StoreError:
                return
        await epic.sign_out(self._http, session.access_token)
