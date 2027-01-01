"""Run by Alembic, from the server at startup or from the ``alembic`` command."""

from __future__ import annotations

from alembic import context
from sqlalchemy import Connection, create_engine

from bastnexus.server.models import Base
from bastnexus.server.settings import load_settings


def _run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


given = context.config.attributes.get("connection")
if given is not None:
    _run(given)
else:
    with create_engine(load_settings().database_url).connect() as opened:
        _run(opened)
