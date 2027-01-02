"""Listing an Epic library, with the titles that Epic makes us look up one by one."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Collection
from itertools import batched

from httpx2 import AsyncClient
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bastnexus.server.models import EpicItem
from bastnexus.server.stores import OwnedGame, Session, StoreError, epic

logger = logging.getLogger(__name__)

_AT_ONCE = 4
_BATCH = 40


async def owned_games(
    http: AsyncClient, database: AsyncSession, session: Session
) -> list[OwnedGame]:
    """List every game, or raise: never returns part of a library.

    Commits the titles it finds as it goes, so that the next try continues from there.
    """
    records = await epic.library(http, session.access_token)
    by_item: dict[tuple[str, str], list[epic.Record]] = {}
    for record in records:
        by_item.setdefault((record.namespace, record.item_id), []).append(record)
    one_each = [apps[0] for apps in by_item.values()]
    await _look_up_new(http, database, session.access_token, one_each)
    found = await database.scalars(select(EpicItem).where(EpicItem.is_game))
    items = {(item.namespace, item.item_id): item for item in found}
    await database.commit()
    minutes = await epic.playtime(http, session)
    games = []
    for key, apps in by_item.items():
        if item := items.get(key):
            # Prefers the Windows app, and otherwise chooses the same one each time.
            app = min(
                (record.app_name for record in apps), key=lambda app: (app != item.windows_app, app)
            )
            games.append(
                OwnedGame(
                    store_id=f"{item.namespace}:{item.item_id}:{app}",
                    title=item.title,
                    minutes_played=minutes.get(app, 0) if minutes else None,
                    last_played_at=None,
                )
            )
    return games


async def _look_up_new(
    http: AsyncClient,
    database: AsyncSession,
    access_token: str,
    records: Collection[epic.Record],
) -> None:
    rows = await database.execute(select(EpicItem.namespace, EpicItem.item_id))
    known = {(row.namespace, row.item_id) for row in rows}
    await database.commit()
    new = [record for record in records if (record.namespace, record.item_id) not in known]
    limit = asyncio.Semaphore(_AT_ONCE)

    async def look_up(record: epic.Record) -> epic.Item | StoreError | None:
        async with limit:
            try:
                return await epic.item(http, access_token, record)
            except StoreError as error:
                return error

    missing = 0
    for batch in batched(new, _BATCH, strict=False):
        answers = await asyncio.gather(*(look_up(record) for record in batch))
        values = [
            {
                "namespace": record.namespace,
                "item_id": record.item_id,
                "title": answer.title,
                "is_game": answer.is_game,
                "windows_app": answer.windows_app,
                "picture": answer.picture,
            }
            for record, answer in zip(batch, answers, strict=True)
            if isinstance(answer, epic.Item)
        ]
        if values:
            # Another account's sync may have just added the same one.
            await database.execute(insert(EpicItem).on_conflict_do_nothing(), values)
            await database.commit()
        for answer in answers:
            if isinstance(answer, StoreError):
                raise answer
        missing += answers.count(None)
    if missing:
        logger.warning("Epic's catalog doesn't know %d library items, so they are hidden", missing)
