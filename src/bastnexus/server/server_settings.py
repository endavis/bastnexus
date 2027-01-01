"""Settings that admins change in the web UI."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bastnexus.server.database import Database
from bastnexus.server.encryption import Cipher, WrongKeyError
from bastnexus.server.igdb import Credentials, Igdb
from bastnexus.server.models import ServerSecret, StoreGame
from bastnexus.server.sessions import require_admin
from bastnexus.server.stores import KeyRefusedError, StoreError, steam

NO_STEAM_KEY = "An admin has to set up Steam first"
_STEAM_KEY = "steam-key"
_IGDB = "igdb"

router = APIRouter(prefix="/settings", tags=["settings"], dependencies=[Depends(require_admin)])


class SettingsInfo(BaseModel):
    """What is set, never the secrets themselves."""

    can_store_secrets: bool
    steam_key_set: bool
    igdb_set: bool
    igdb_problem: str | None
    """Why looking up games fails at the moment."""
    igdb_found: int
    igdb_total: int
    """How many of the stores' games were found, out of how many."""


class SteamKey(BaseModel):
    """A Steam Web API key."""

    key: Annotated[SecretStr, Field(max_length=100)]


class IgdbCredentials(BaseModel):
    """The client ID and secret of a Twitch app."""

    client_id: Annotated[str, Field(max_length=100)]
    client_secret: Annotated[SecretStr, Field(max_length=100)]


async def _load(cipher: Cipher | None, database: AsyncSession, name: str) -> str | None:
    row = await database.get(ServerSecret, name)
    if row is None or cipher is None:
        return None
    try:
        return cipher.decrypt(row.value, name)
    except WrongKeyError:
        return None


async def _save(cipher: Cipher, database: AsyncSession, name: str, secret: str) -> None:
    value = cipher.encrypt(secret, name)
    await database.execute(
        insert(ServerSecret)
        .values(name=name, value=value)
        .on_conflict_do_update(index_elements=["name"], set_={"value": value})
    )
    await database.commit()


async def _delete(database: AsyncSession, name: str) -> None:
    await database.execute(delete(ServerSecret).where(ServerSecret.name == name))
    await database.commit()


def _cipher(request: Request) -> Cipher:
    cipher: Cipher | None = request.app.state.cipher
    if cipher is None:
        raise HTTPException(409, "BASTNEXUS_SECRET_KEY is not set on the server")
    return cipher


async def steam_key(cipher: Cipher | None, database: AsyncSession) -> str | None:
    """Return the key for Steam's Web API, if there is one that can be read."""
    return await _load(cipher, database, _STEAM_KEY)


async def igdb_credentials(cipher: Cipher | None, database: AsyncSession) -> Credentials | None:
    """Return the credentials for IGDB, if there are any that can be read."""
    saved = await _load(cipher, database, _IGDB)
    return Credentials(**json.loads(saved)) if saved else None


@router.get("")
async def get_settings(request: Request, database: Database) -> SettingsInfo:
    """Say what is set."""
    cipher: Cipher | None = request.app.state.cipher
    counts = select(func.count(StoreGame.igdb_id), func.count())
    found, total = (await database.execute(counts.select_from(StoreGame))).one()
    return SettingsInfo(
        can_store_secrets=cipher is not None,
        steam_key_set=await steam_key(cipher, database) is not None,
        igdb_set=await igdb_credentials(cipher, database) is not None,
        igdb_problem=request.app.state.metadata.problem,
        igdb_found=found,
        igdb_total=total,
    )


@router.put("/steam-key", status_code=204)
async def set_steam_key(request: Request, body: SteamKey, database: Database) -> None:
    """Check a key with Steam, then save it encrypted."""
    cipher = _cipher(request)
    key = body.key.get_secret_value().strip()
    if len(key) != 32 or not key.isalnum() or not key.isascii():
        raise HTTPException(422, "A Steam key has 32 letters and digits")
    try:
        await steam.check_key(request.app.state.http, key)
    except KeyRefusedError:
        raise HTTPException(422, "Steam does not accept this key") from None
    except StoreError as error:
        raise HTTPException(502, str(error)) from None
    await _save(cipher, database, _STEAM_KEY, key)


@router.delete("/steam-key", status_code=204)
async def delete_steam_key(database: Database) -> None:
    """Forget the key. Libraries stay, but can't be synced."""
    await _delete(database, _STEAM_KEY)


@router.put("/igdb", status_code=204)
async def set_igdb(request: Request, body: IgdbCredentials, database: Database) -> None:
    """Check credentials with Twitch, then save them encrypted. Lookups start by themselves."""
    cipher = _cipher(request)
    credentials = Credentials(
        client_id=body.client_id.strip(),
        client_secret=body.client_secret.get_secret_value().strip(),
    )
    both = credentials.client_id + credentials.client_secret
    complete = credentials.client_id and credentials.client_secret
    if not complete or not both.isalnum() or not both.isascii():
        raise HTTPException(422, "The client ID and secret have only letters and digits")
    try:
        await Igdb(request.app.state.http, credentials).sign_in()
    except KeyRefusedError as error:
        raise HTTPException(422, str(error)) from None
    except StoreError as error:
        raise HTTPException(502, str(error)) from None
    await _save(cipher, database, _IGDB, json.dumps(asdict(credentials)))
    request.app.state.metadata.reset()


@router.delete("/igdb", status_code=204)
async def delete_igdb(request: Request, database: Database) -> None:
    """Forget the credentials. What was found stays."""
    await _delete(database, _IGDB)
    request.app.state.metadata.reset()
