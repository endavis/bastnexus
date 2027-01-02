"""The FastAPI application."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from httpx2 import AsyncBaseTransport, AsyncClient
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from bastnexus import __version__
from bastnexus.server import accounts, library, server_settings
from bastnexus.server.artwork import Artwork
from bastnexus.server.database import migrate
from bastnexus.server.encryption import Cipher
from bastnexus.server.metadata import Metadata
from bastnexus.server.passwords import Throttle
from bastnexus.server.sessions import require_header
from bastnexus.server.settings import Settings, load_settings
from bastnexus.server.stores import routes as stores
from bastnexus.server.stores.background import BackgroundSyncs

logger = logging.getLogger(__name__)

health = APIRouter(prefix="/health", tags=["health"])


class Health(BaseModel):
    """The state of the server."""

    status: str
    version: str


@health.get("/live")
async def live() -> Health:
    """Report that the process runs. Never checks the database, so an outage cannot restart it."""
    return Health(status="ok", version=__version__)


@health.get(
    "/ready", responses={503: {"description": "The database cannot be reached or is not ready"}}
)
async def ready(request: Request) -> Health:
    """Report that the server can do its work, which needs the database."""
    engine: AsyncEngine = request.app.state.engine
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError) as error:
        # Logged, not returned: the message names the database host and user.
        logger.warning("Database check failed: %s", error)
        raise HTTPException(503, "The database cannot be reached") from None
    if not request.app.state.ready:
        raise HTTPException(503, "The database is not ready")
    return Health(status="ok", version=__version__)


def _serve_web(app: FastAPI, web_dir: Path) -> None:
    """Serve the built web UI, with index.html for every page the browser router owns."""
    app.mount("/assets", StaticFiles(directory=web_dir / "assets"), name="assets")
    index = web_dir / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    async def page(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404)
        # Hashed assets may be cached forever; the page that names them may not.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


async def _prepare(app: FastAPI) -> None:
    """Bring the database up to date, trying until it works."""
    delay = 1
    while True:
        try:
            await migrate(app.state.engine)
            async with AsyncSession(app.state.engine) as database:
                set_up = await accounts.has_users(database)
        except (OperationalError, InterfaceError) as error:
            logger.warning("The database cannot be reached yet: %s", error.orig)
        except Exception:
            logger.exception("The database could not be updated")
        else:
            break
        await asyncio.sleep(delay)
        delay = min(delay * 2, 15)
    if not set_up:
        app.state.setup_code = accounts.new_setup_code()
        # A warning, because those are always shown.
        logger.warning(
            "No accounts yet. Open BastNexus and use this setup code: %s", app.state.setup_code
        )
    app.state.ready = True


async def _database_down(_: Request, error: Exception) -> JSONResponse:
    logger.warning("Database error: %s", error)
    return JSONResponse({"detail": "The database cannot be reached"}, 503)


def create_app(
    settings: Settings | None = None, transport: AsyncBaseTransport | None = None
) -> FastAPI:
    """Build the application. Tests pass a *transport* that stands in for the stores."""
    settings = settings or load_settings()
    engine = create_async_engine(
        settings.database_url, pool_pre_ping=True, connect_args={"connect_timeout": 5}
    )

    # Redirects are not followed: they could carry a key or token to another server.
    http = AsyncClient(
        transport=transport,
        timeout=20,
        follow_redirects=False,
        headers={"User-Agent": "game-library/1.0"},
    )
    # It logs the address of every request, and Steam wants its key in the address.
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async def work() -> None:
            await _prepare(app)
            async with asyncio.TaskGroup() as group:
                group.create_task(app.state.syncs.run_schedule())
                group.create_task(app.state.metadata.run_schedule())
                group.create_task(app.state.artwork.run_schedule())

        working = asyncio.create_task(work())
        yield
        working.cancel()
        with suppress(asyncio.CancelledError):
            await working
        await app.state.syncs.stop()
        await http.aclose()
        await engine.dispose()

    app = FastAPI(
        title="BastNexus",
        version=__version__,
        lifespan=lifespan,
        openapi_url="/api/openapi.json",
        docs_url="/api/docs",
        redoc_url=None,
    )
    app.state.engine = engine
    app.state.ready = False
    app.state.setup_code = None
    app.state.throttle = Throttle()
    app.state.http = http
    app.state.cipher = Cipher(settings.encryption_key) if settings.encryption_key else None
    app.state.syncs = BackgroundSyncs(engine, http, app.state.cipher)
    app.state.metadata = Metadata(engine, http, app.state.cipher)
    app.state.artwork = Artwork(engine, http, app.state.cipher)
    app.state.sign_ins = stores.PendingSignIns()
    app.add_exception_handler(OperationalError, _database_down)
    routers = (
        health,
        accounts.auth,
        accounts.users,
        server_settings.router,
        stores.router,
        library.router,
    )
    for router in routers:
        app.include_router(router, prefix="/api/v1", dependencies=[Depends(require_header)])
    if settings.web_dir:
        _serve_web(app, settings.web_dir)
    return app
