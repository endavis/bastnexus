"""Setup, signing in and out, and managing users."""

from __future__ import annotations

import re
import secrets
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from bastnexus.server.database import Database, Lock, lock
from bastnexus.server.models import LoginSession, Role, User
from bastnexus.server.passwords import NewPassword, hash_now, hash_password, verify_password
from bastnexus.server.sessions import (
    COOKIE,
    CurrentSession,
    MaybeSession,
    require_admin,
    start_session,
)
from bastnexus.server.settings import Settings

USERNAME = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$"

NewUsername = Annotated[str, Field(pattern=USERNAME)]

auth = APIRouter(prefix="/auth", tags=["auth"])
users = APIRouter(prefix="/users", tags=["users"], dependencies=[Depends(require_admin)])


class UserInfo(BaseModel):
    """A user, without anything secret."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    role: Role
    created_at: datetime


class SessionInfo(BaseModel):
    """What the web UI shows first."""

    user: UserInfo | None
    setup_required: bool


class Setup(BaseModel):
    """The first admin."""

    code: str = Field(max_length=100)
    username: NewUsername
    password: NewPassword


class Login(BaseModel):
    """A username and password."""

    username: str = Field(max_length=256)
    password: SecretStr = Field(max_length=256)


class PasswordChange(BaseModel):
    """A user's own new password."""

    current_password: SecretStr = Field(max_length=256)
    new_password: NewPassword


class NewUser(BaseModel):
    """A user added by an admin."""

    username: NewUsername
    password: NewPassword
    role: Role = Role.MEMBER


class UserChange(BaseModel):
    """Changes an admin makes to a user. Anything left out stays the same."""

    role: Role | None = None
    password: NewPassword | None = None


def new_setup_code() -> str:
    """Make a code that is short enough to type and too long to guess."""
    return "-".join(secrets.token_hex(2) for _ in range(3))


async def has_users(database: AsyncSession) -> bool:
    """Say whether the server has been set up."""
    return await database.scalar(select(User.id).limit(1)) is not None


@auth.get("/session")
async def get_session(request: Request, session: MaybeSession) -> SessionInfo:
    """Say who is signed in, and whether the server still needs its first admin."""
    return SessionInfo(
        user=UserInfo.model_validate(session.user) if session else None,
        setup_required=request.app.state.setup_code is not None,
    )


@auth.post("/setup", status_code=201)
async def setup(request: Request, response: Response, body: Setup, database: Database) -> UserInfo:
    """Create the first admin and sign them in."""
    code: str | None = request.app.state.setup_code
    if code is None:
        raise HTTPException(409, "The server is already set up")
    if not secrets.compare_digest(body.code.strip().lower().encode(), code.encode()):
        raise HTTPException(403, "Wrong setup code")
    password_hash = await hash_password(body.password)
    await lock(database, Lock.ACCOUNTS)
    if await has_users(database):
        raise HTTPException(409, "The server is already set up")
    user = User(username=body.username, password_hash=password_hash, role=Role.ADMIN)
    database.add(user)
    await database.flush()
    await start_session(request, response, database, user)
    await database.commit()
    request.app.state.setup_code = None
    return UserInfo.model_validate(user)


@auth.post("/login")
async def login(request: Request, response: Response, body: Login, database: Database) -> UserInfo:
    """Sign in."""
    name = body.username.lower()
    if not request.app.state.throttle.attempt(name):
        raise HTTPException(429, "Too many attempts. Try again in a few minutes")
    user = None
    if re.fullmatch(USERNAME, body.username):
        user = await database.scalar(select(User).where(func.lower(User.username) == name))
    if not await verify_password(user.password_hash if user else None, body.password) or not user:
        raise HTTPException(401, "Wrong username or password")
    request.app.state.throttle.succeeded(name)
    await start_session(request, response, database, user)
    await database.commit()
    return UserInfo.model_validate(user)


@auth.post("/logout", status_code=204)
async def logout(response: Response, session: MaybeSession, database: Database) -> None:
    """Sign out on this browser. Works when already signed out."""
    if session:
        await database.execute(
            delete(LoginSession).where(LoginSession.token_hash == session.token_hash)
        )
        await database.commit()
    response.delete_cookie(COOKIE)


@auth.put("/password", status_code=204)
async def change_password(
    request: Request, body: PasswordChange, session: CurrentSession, database: Database
) -> None:
    """Change your own password, and sign out your other browsers."""
    user = session.user
    name = user.username.lower()
    if not request.app.state.throttle.attempt(name):
        raise HTTPException(429, "Too many attempts. Try again in a few minutes")
    if not await verify_password(user.password_hash, body.current_password):
        raise HTTPException(403, "The current password is wrong")
    request.app.state.throttle.succeeded(name)
    user.password_hash = await hash_password(body.new_password)
    await database.execute(
        delete(LoginSession).where(
            LoginSession.user_id == user.id, LoginSession.token_hash != session.token_hash
        )
    )
    await database.commit()


@users.get("")
async def list_users(database: Database) -> list[UserInfo]:
    """List everyone, by name."""
    found = await database.scalars(select(User).order_by(func.lower(User.username)))
    return [UserInfo.model_validate(user) for user in found]


@users.post("", status_code=201)
async def add_user(body: NewUser, database: Database) -> UserInfo:
    """Add a user."""
    user = User(
        username=body.username, password_hash=await hash_password(body.password), role=body.role
    )
    database.add(user)
    try:
        await database.commit()
    except IntegrityError:
        raise HTTPException(409, "That username is taken") from None
    return UserInfo.model_validate(user)


async def _find(database: AsyncSession, user_id: UUID) -> User:
    user = await database.get(User, user_id)
    if user is None:
        raise HTTPException(404, "No such user")
    return user


async def _keep_an_admin(database: AsyncSession, user: User) -> None:
    """Refuse when *user* is the only admin. Needs the accounts lock."""
    other = select(User.id).where(User.role == Role.ADMIN, User.id != user.id).limit(1)
    if await database.scalar(other) is None:
        raise HTTPException(409, "The server needs at least one admin")


@users.patch("/{user_id}")
async def change_user(user_id: UUID, body: UserChange, database: Database) -> UserInfo:
    """Change a user's role or password. A new password signs them out everywhere."""
    password_hash = await hash_password(body.password) if body.password else None
    await lock(database, Lock.ACCOUNTS)
    user = await _find(database, user_id)
    if body.role:
        if user.role is Role.ADMIN and body.role is not Role.ADMIN:
            await _keep_an_admin(database, user)
        user.role = body.role
    if password_hash:
        user.password_hash = password_hash
        await database.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    await database.commit()
    return UserInfo.model_validate(user)


@users.delete("/{user_id}", status_code=204)
async def delete_user(user_id: UUID, database: Database) -> None:
    """Delete a user and sign them out everywhere."""
    await lock(database, Lock.ACCOUNTS)
    user = await _find(database, user_id)
    if user.role is Role.ADMIN:
        await _keep_an_admin(database, user)
    await database.delete(user)
    await database.commit()


def reset_password(settings: Settings, username: str, password: SecretStr) -> bool:
    """Set a password from the command line. False when there is no such user."""
    engine = create_engine(settings.database_url, connect_args={"connect_timeout": 5})
    try:
        with Session(engine) as database:
            user = database.scalar(
                select(User).where(func.lower(User.username) == username.lower())
            )
            if user is None:
                return False
            user.password_hash = hash_now(password)
            database.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
            database.commit()
            return True
    finally:
        engine.dispose()
