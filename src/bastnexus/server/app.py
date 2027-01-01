"""The FastAPI application."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from bastnexus import __version__
from bastnexus.server.settings import Settings, load_settings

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


@health.get("/ready", responses={503: {"description": "The database cannot be reached"}})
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


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application."""
    settings = settings or load_settings()
    engine = create_async_engine(
        settings.database_url, pool_pre_ping=True, connect_args={"connect_timeout": 5}
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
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
    app.include_router(health, prefix="/api/v1")
    if settings.web_dir:
        _serve_web(app, settings.web_dir)
    return app
