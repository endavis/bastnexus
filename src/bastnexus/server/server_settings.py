"""Settings that admins change in the web UI."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bastnexus.server.database import Database
from bastnexus.server.encryption import Cipher, WrongKeyError
from bastnexus.server.models import ServerSecret
from bastnexus.server.sessions import require_admin
from bastnexus.server.stores import KeyRefusedError, StoreError, steam

NO_STEAM_KEY = "An admin has to set up Steam first"
_STEAM_KEY = "steam-key"

router = APIRouter(prefix="/settings", tags=["settings"], dependencies=[Depends(require_admin)])


class SettingsInfo(BaseModel):
    """What is set, never the secrets themselves."""

    can_store_secrets: bool
    steam_key_set: bool


class SteamKey(BaseModel):
    """A Steam Web API key."""

    key: Annotated[SecretStr, Field(max_length=100)]


async def steam_key(cipher: Cipher | None, database: AsyncSession) -> str | None:
    """Return the key for Steam's Web API, if there is one that can be read."""
    row = await database.get(ServerSecret, _STEAM_KEY)
    if row is None or cipher is None:
        return None
    try:
        return cipher.decrypt(row.value, _STEAM_KEY)
    except WrongKeyError:
        return None


@router.get("")
async def get_settings(request: Request, database: Database) -> SettingsInfo:
    """Say what is set."""
    cipher: Cipher | None = request.app.state.cipher
    return SettingsInfo(
        can_store_secrets=cipher is not None,
        steam_key_set=await steam_key(cipher, database) is not None,
    )


@router.put("/steam-key", status_code=204)
async def set_steam_key(request: Request, body: SteamKey, database: Database) -> None:
    """Check a key with Steam, then save it encrypted."""
    cipher: Cipher | None = request.app.state.cipher
    if cipher is None:
        raise HTTPException(409, "BASTNEXUS_SECRET_KEY is not set on the server")
    key = body.key.get_secret_value().strip()
    if len(key) != 32 or not key.isalnum() or not key.isascii():
        raise HTTPException(422, "A Steam key has 32 letters and digits")
    try:
        await steam.check_key(request.app.state.http, key)
    except KeyRefusedError:
        raise HTTPException(422, "Steam does not accept this key") from None
    except StoreError as error:
        raise HTTPException(502, str(error)) from None
    value = cipher.encrypt(key, _STEAM_KEY)
    await database.execute(
        insert(ServerSecret)
        .values(name=_STEAM_KEY, value=value)
        .on_conflict_do_update(index_elements=["name"], set_={"value": value})
    )
    await database.commit()


@router.delete("/steam-key", status_code=204)
async def delete_steam_key(database: Database) -> None:
    """Forget the key. Libraries stay, but can't be synced."""
    await database.execute(delete(ServerSecret).where(ServerSecret.name == _STEAM_KEY))
    await database.commit()
