"""Running syncs in the background, on request and on a schedule."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from httpx2 import AsyncClient
from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from bastnexus.server.encryption import Cipher
from bastnexus.server.models import StoreAccount
from bastnexus.server.server_settings import NO_STEAM_KEY, steam_key
from bastnexus.server.stores import StoreError, steam
from bastnexus.server.stores.sync import save_library

logger = logging.getLogger(__name__)

SYNC_EVERY = timedelta(hours=6)
RETRY_AFTER = timedelta(hours=1)
_CHECK_SECONDS = 60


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
            key = await steam_key(self.cipher, database)
            # Ends the transaction, so that a slow store doesn't keep a connection busy.
            await database.commit()
            if key is None:
                raise StoreError(NO_STEAM_KEY)
            games = await steam.owned_games(self._http, key, account.external_id)
            await save_library(database, account, games)
            await database.commit()
