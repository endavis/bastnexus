"""Signed-in browsers: the session cookie, and who a request comes from."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from bastnexus.server.database import Database
from bastnexus.server.models import LoginSession, Role, User

COOKIE = "bastnexus_session"
LIFETIME = timedelta(days=30)
RENEW_AFTER = timedelta(days=1)
"""A session in use is extended at most this often, so that most requests only read."""

CSRF_HEADER = "X-BastNexus"


def require_header(request: Request) -> None:
    """Refuse changes without our header.

    Another website can make a browser send a request with its cookies, but not with a custom
    header: the browser asks the server for permission first, and the server never gives it.
    """
    if request.method not in {"GET", "HEAD", "OPTIONS"} and CSRF_HEADER not in request.headers:
        raise HTTPException(403, f"The {CSRF_HEADER} header is missing")


def _hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def _set_cookie(request: Request, response: Response, token: str) -> None:
    # A proxy that handles HTTPS reports it in this header. A browser that lies about it only
    # loses its own cookie.
    scheme = request.headers.get("X-Forwarded-Proto", request.url.scheme)
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=scheme == "https",
    )


async def start_session(
    request: Request, response: Response, database: AsyncSession, user: User
) -> None:
    """Sign *user* in on this browser. The caller commits."""
    now = datetime.now(UTC)
    await database.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    token = secrets.token_urlsafe(32)
    database.add(LoginSession(token_hash=_hash(token), user_id=user.id, expires_at=now + LIFETIME))
    _set_cookie(request, response, token)


async def _current_session(
    request: Request, response: Response, database: Database
) -> LoginSession | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    now = datetime.now(UTC)
    session = await database.scalar(
        select(LoginSession)
        .options(joinedload(LoginSession.user))
        .where(LoginSession.token_hash == _hash(token), LoginSession.expires_at > now)
    )
    if session and session.expires_at < now + LIFETIME - RENEW_AFTER:
        await database.execute(
            update(LoginSession)
            .where(LoginSession.token_hash == session.token_hash)
            .values(expires_at=now + LIFETIME)
        )
        await database.commit()
        _set_cookie(request, response, token)
    return session


MaybeSession = Annotated[LoginSession | None, Depends(_current_session)]


def _signed_in(session: MaybeSession) -> LoginSession:
    if session is None:
        raise HTTPException(401, "Sign in first")
    return session


CurrentSession = Annotated[LoginSession, Depends(_signed_in)]


def require_admin(session: CurrentSession) -> None:
    """Refuse everyone but admins."""
    if session.user.role is not Role.ADMIN:
        raise HTTPException(403, "Only admins can do this")
