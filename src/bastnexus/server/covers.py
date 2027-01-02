"""Cover images, which are kept in the database so that browsers never ask anyone else for them."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from bastnexus.server.models import Cover, IgdbGame, StoreGame

_MOST_BYTES = 1_000_000


def media_type(image: bytes) -> str | None:
    """Tell what kind of picture *image* is. Other files, such as SVG, can hold scripts."""
    if image.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if image.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image.startswith(b"RIFF") and image[8:12] == b"WEBP":
        return "image/webp"
    return None


def usable(image: bytes) -> bytes | None:
    """Return *image* if it is a picture of a sensible size."""
    return image if len(image) <= _MOST_BYTES and media_type(image) else None


async def remove_unused(database: AsyncSession) -> None:
    """Remove the covers that no game has any more."""
    from_igdb = select(IgdbGame.cover).where(IgdbGame.cover.is_not(None))
    from_stores = select(StoreGame.artwork).where(StoreGame.artwork.is_not(None))
    await database.execute(
        delete(Cover)
        .where(Cover.image_id.not_in(from_igdb), Cover.image_id.not_in(from_stores))
        .execution_options(synchronize_session=False)
    )
