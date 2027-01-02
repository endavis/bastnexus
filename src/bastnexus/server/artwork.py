"""Fetching the stores' own pictures, in the background, for games without a cover from IGDB."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from itertools import batched
from uuid import UUID

from httpx2 import AsyncClient, HTTPError
from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from bastnexus.server.covers import remove_unused, usable
from bastnexus.server.database import Lock, lock
from bastnexus.server.encryption import Cipher
from bastnexus.server.models import Cover, EpicItem, IgdbGame, Store, StoreGame
from bastnexus.server.server_settings import igdb_credentials
from bastnexus.server.stores import StoreError, gog, steam

logger = logging.getLogger(__name__)

REFRESH_EVERY = timedelta(days=30)
_CHECK_SECONDS = 10
_RETRY_SECONDS = 600
_AT_ONCE = 5
_BATCH = 50

_Picture = tuple[str, bytes]
"""An address and what is there."""


class Artwork:
    """Keeps the pictures from the stores up to date."""

    def __init__(self, engine: AsyncEngine, http: AsyncClient, cipher: Cipher | None) -> None:
        self._engine = engine
        self._http = http
        self._cipher = cipher
        self._busy = asyncio.Lock()
        self._retry_at = dict.fromkeys(Store, 0.0)

    async def run_schedule(self) -> None:
        """Keep fetching pictures that are due."""
        while True:
            now = time.monotonic()
            await self.fetch_due([store for store in Store if now >= self._retry_at[store]])
            await asyncio.sleep(_CHECK_SECONDS)

    async def fetch_due(self, stores: Iterable[Store] = Store) -> None:
        """Fetch what is missing or old. Never raises, and one store doesn't hold up another."""
        async with self._busy:
            for store in stores:
                try:
                    await self._fetch_due(store)
                    continue
                except (StoreError, SQLAlchemyError, OSError) as error:
                    logger.warning("Pictures from %s could not be fetched: %s", store.value, error)
                except Exception:
                    logger.exception("Fetching pictures from %s failed", store.value)
                self._retry_at[store] = time.monotonic() + _RETRY_SECONDS

    async def _fetch_due(self, store: Store) -> None:
        async with AsyncSession(self._engine, expire_on_commit=False) as database:
            entries = await self._due(database, store)
            for batch in batched(entries, _BATCH, strict=False):
                addresses = await self._addresses(database, store, batch)
                # Ends the transaction, so that waiting doesn't keep a connection busy.
                await database.commit()
                known = [entry for entry in batch if entry.id in addresses]
                for few in batched(known, _AT_ONCE, strict=False):
                    await self._fetch(database, few, addresses)
            await remove_unused(database)
            await database.commit()

    async def _due(self, database: AsyncSession, store: Store) -> Sequence[StoreGame]:
        """Find the entries that need a picture, and drop those that IGDB has one for by now."""
        from_igdb = (
            select(IgdbGame.id)
            .join(Cover, Cover.image_id == IgdbGame.cover)
            .where(Cover.image.is_not(None))
        )
        await lock(database, Lock.GAMES)
        await database.execute(
            update(StoreGame)
            .where(StoreGame.artwork.is_not(None), StoreGame.igdb_id.in_(from_igdb))
            .values(artwork=None, artwork_tried_at=None)
            .execution_options(synchronize_session=False)
        )
        tried = StoreGame.artwork_tried_at
        question = (
            select(StoreGame)
            .outerjoin(IgdbGame, IgdbGame.id == StoreGame.igdb_id)
            .outerjoin(Cover, Cover.image_id == IgdbGame.cover)
            .where(
                StoreGame.store == store,
                or_(tried.is_(None), tried < datetime.now(UTC) - REFRESH_EVERY),
                # A cover that IGDB has, but that isn't here yet, is on its way.
                or_(IgdbGame.cover.is_(None), Cover.id.is_not(None) & Cover.image.is_(None)),
            )
        )
        if await igdb_credentials(self._cipher, database):
            question = question.where(StoreGame.igdb_tried_at.is_not(None))
        entries = (await database.scalars(question)).all()
        await database.commit()
        return entries

    async def _addresses(
        self, database: AsyncSession, store: Store, entries: Sequence[StoreGame]
    ) -> dict[UUID, list[str]]:
        """Return where each entry's pictures are, best first. Leaves out what isn't known yet."""
        match store:
            case Store.STEAM:
                found = await steam.pictures(self._http, [entry.store_id for entry in entries])
                return {entry.id: found.get(entry.store_id, []) for entry in entries}
            case Store.GOG:
                addresses: dict[UUID, list[str]] = {}
                for few in batched(entries, _AT_ONCE, strict=False):
                    answers = await asyncio.gather(
                        *(gog.pictures(self._http, entry.store_id) for entry in few)
                    )
                    addresses |= {
                        entry.id: answer for entry, answer in zip(few, answers, strict=True)
                    }
                return addresses
            case Store.EPIC:
                # Only a signed-in user can ask Epic, so its sync has already done that.
                items = await database.scalars(
                    select(EpicItem).where(
                        EpicItem.item_id.in_([entry.store_id.split(":")[1] for entry in entries])
                    )
                )
                pictures = {(item.namespace, item.item_id): item.picture for item in items}
                return {
                    entry.id: [picture] if (picture := pictures[key]) else []
                    for entry in entries
                    if (key := _epic_key(entry)) in pictures
                }

    async def _fetch(
        self,
        database: AsyncSession,
        entries: Sequence[StoreGame],
        addresses: Mapping[UUID, list[str]],
    ) -> None:
        answers = await asyncio.gather(
            *(self._first(addresses[entry.id]) for entry in entries), return_exceptions=True
        )
        await lock(database, Lock.GAMES)
        for entry, answer in zip(entries, answers, strict=True):
            if isinstance(answer, BaseException):
                continue
            if answer:
                await database.execute(
                    insert(Cover)
                    .values(image_id=answer[0], image=answer[1])
                    .on_conflict_do_nothing(index_elements=["image_id"])
                )
            await database.execute(
                update(StoreGame)
                .where(StoreGame.id == entry.id)
                .values(artwork=answer[0] if answer else None, artwork_tried_at=datetime.now(UTC))
                .execution_options(synchronize_session=False)
            )
        await database.commit()
        for answer in answers:
            if isinstance(answer, BaseException):
                raise answer

    async def _first(self, addresses: Iterable[str]) -> _Picture | None:
        """Fetch the first picture that exists and can be used."""
        for address in addresses:
            try:
                response = await self._http.get(address)
            except HTTPError:
                raise StoreError("The store's pictures can't be reached") from None
            if response.status_code == 429 or response.status_code >= 500:
                raise StoreError("The store answered with an error instead of a picture")
            if response.status_code == 200 and (image := usable(response.content)):
                return address, image
        return None


def _epic_key(entry: StoreGame) -> tuple[str, str]:
    namespace, item_id, _ = entry.store_id.split(":", 2)
    return namespace, item_id
