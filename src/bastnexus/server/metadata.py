"""Looking up the library's games in IGDB, in the background."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from itertools import batched

from httpx2 import AsyncClient
from sqlalchemy import delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from bastnexus.server.database import Lock, lock
from bastnexus.server.encryption import Cipher
from bastnexus.server.igdb import Credentials, Details, Igdb, get_cover
from bastnexus.server.matching import join_same
from bastnexus.server.models import Cover, IgdbGame, Store, StoreGame
from bastnexus.server.server_settings import igdb_credentials
from bastnexus.server.stores import StoreError

logger = logging.getLogger(__name__)

REFRESH_EVERY = timedelta(days=30)
_CHECK_SECONDS = 10
_RETRY_SECONDS = 600
_COVERS_AT_ONCE = 5
_BATCH = 50  # keeps the questions short, and the answers under IGDB's limit


class Metadata:
    """Keeps what is known about games up to date."""

    def __init__(self, engine: AsyncEngine, http: AsyncClient, cipher: Cipher | None) -> None:
        self._engine = engine
        self._http = http
        self._cipher = cipher
        self._igdb: Igdb | None = None
        self._busy = asyncio.Lock()
        self._retry_at = 0.0
        self.problem: str | None = None
        """Why the last try failed, in words for the admin."""

    def reset(self) -> None:
        """Forget earlier problems, because the credentials have changed."""
        self.problem = None
        self._retry_at = 0.0

    async def run_schedule(self) -> None:
        """Keep looking up games that are due."""
        while True:
            if time.monotonic() >= self._retry_at:
                await self.look_up_due()
            await asyncio.sleep(_CHECK_SECONDS)

    async def look_up_due(self) -> None:
        """Look up every game that is new, or was last looked up long ago. Never raises."""
        async with self._busy:
            try:
                await self._look_up_due()
                self.problem = None
                return
            except StoreError as error:
                self.problem = str(error)
            except (SQLAlchemyError, OSError) as error:
                logger.warning("Games could not be looked up: %s", error)
            except Exception:
                logger.exception("Looking up games failed")
                self.problem = "Something unexpected went wrong. The server's log has the details"
            self._retry_at = time.monotonic() + _RETRY_SECONDS

    async def _look_up_due(self) -> None:
        tried = StoreGame.igdb_tried_at
        due = or_(tried.is_(None), tried < datetime.now(UTC) - REFRESH_EVERY)
        async with AsyncSession(self._engine, expire_on_commit=False) as database:
            credentials = await igdb_credentials(self._cipher, database)
            if credentials is None:
                return
            entries = (await database.scalars(select(StoreGame).where(due))).all()
            # Ends the transaction, so that waiting for IGDB doesn't keep a connection busy.
            await database.commit()
            if entries:
                await self._look_up_all(database, credentials, entries)
            await self._get_covers(database)

    async def _look_up_all(
        self, database: AsyncSession, credentials: Credentials, entries: Sequence[StoreGame]
    ) -> None:
        if self._igdb is None or self._igdb.credentials != credentials:
            self._igdb = Igdb(self._http, credentials)
        for store in Store:
            ours = [entry for entry in entries if entry.store == store]
            for batch in batched(ours, _BATCH, strict=False):
                await self._look_up(database, self._igdb, store, batch)
        await join_same(database)
        await database.commit()

    async def _get_covers(self, database: AsyncSession) -> None:
        """Fetch the covers that are missing, and remove those that no game has any more."""
        used = select(IgdbGame.cover).where(IgdbGame.cover.is_not(None))
        await database.execute(
            delete(Cover)
            .where(Cover.image_id.not_in(used))
            .execution_options(synchronize_session=False)
        )
        have = select(Cover.image_id)
        missing = (await database.scalars(used.where(IgdbGame.cover.not_in(have)).distinct())).all()
        await database.commit()
        for batch in batched(missing, _COVERS_AT_ONCE, strict=False):
            answers = await asyncio.gather(
                *(get_cover(self._http, str(image_id)) for image_id in batch),
                return_exceptions=True,
            )
            failures = [answer for answer in answers if isinstance(answer, BaseException)]
            database.add_all(
                Cover(image_id=image_id, image=answer)
                for image_id, answer in zip(batch, answers, strict=True)
                if not isinstance(answer, BaseException)
            )
            await database.commit()
            database.expunge_all()  # images need not stay in memory
            if failures:
                raise failures[0]

    async def _look_up(
        self, database: AsyncSession, igdb: Igdb, store: Store, entries: Sequence[StoreGame]
    ) -> None:
        by_id = await igdb.by_store_id(store, [entry.store_id for entry in entries])
        rest = sorted({entry.title for entry in entries if entry.store_id not in by_id})
        by_title = await igdb.by_title(store, rest)
        found = {
            entry.id: game
            for entry in entries
            if (game := by_id.get(entry.store_id) or by_title.get(entry.title))
        }
        await lock(database, Lock.GAMES)
        await _save(database, {game.id: game for game in found.values()})
        now = datetime.now(UTC)
        for entry in entries:
            # What was found once is kept, even if IGDB doesn't know it any more.
            new = {"igdb_id": found[entry.id].id} if entry.id in found else {}
            await database.execute(
                update(StoreGame)
                .where(StoreGame.id == entry.id)
                .values(igdb_tried_at=now, **new)
                .execution_options(synchronize_session=False)
            )
        await database.commit()


async def _save(database: AsyncSession, games: dict[int, Details]) -> None:
    if not games:
        return
    add = insert(IgdbGame)
    fields = ("name", "summary", "released", "genres", "cover")
    await database.execute(
        add.on_conflict_do_update(
            index_elements=["id"], set_={field: add.excluded[field] for field in fields}
        ),
        [
            {
                "id": game.id,
                "name": game.name,
                "summary": game.summary,
                "released": game.released,
                "genres": list(game.genres),
                "cover": game.cover,
            }
            for game in games.values()
        ],
    )
