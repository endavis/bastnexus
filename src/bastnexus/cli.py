"""Command-line interface for bastnexus.

This module defines the user-facing CLI for the package. It is registered
as a console script via ``[project.scripts]`` in ``pyproject.toml``:

.. code-block:: toml

    [project.scripts]
    bastnexus = "bastnexus.cli:main"

The CLI is built with `click`_ and uses a :class:`click.Group` as the top
level entry point so new subcommands can be added by decorating functions
with ``@main.command()``.

.. _click: https://click.palletsprojects.com/
"""

from __future__ import annotations

import click

from bastnexus import __version__
from bastnexus.core import greet as _greet

_NO_SERVER = "The server is not installed: this copy of BastNexus lacks the 'server' extra."


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(version=__version__)
def main() -> None:
    """bastnexus command-line interface."""


@main.command()
@click.option(
    "--name",
    "-n",
    default="World",
    show_default=True,
    help="Name to greet.",
)
def greet(name: str) -> None:
    """Print a greeting for NAME."""
    click.echo(_greet(name))


@main.command()
@click.option("--host", default="127.0.0.1", show_default=True, help="Address to listen on.")
@click.option("--port", default=8000, show_default=True, help="Port to listen on.")
def server(host: str, port: int) -> None:
    """Run the web server."""
    try:
        import uvicorn
    except ImportError:
        raise click.ClickException(_NO_SERVER) from None

    uvicorn.run("bastnexus.server.app:create_app", factory=True, host=host, port=port)


@main.command("reset-password")
@click.argument("username")
@click.password_option(help="The new password. Asked for when left out, which is safer.")
def reset_password(username: str, password: str) -> None:
    """Set a new password for USERNAME and sign them out everywhere.

    For when no admin can sign in. Run it where the server runs, with the same settings.
    """
    try:
        from pydantic import SecretStr
        from sqlalchemy.exc import OperationalError

        from bastnexus.server import accounts, passwords
        from bastnexus.server.settings import load_settings
    except ImportError:
        raise click.ClickException(_NO_SERVER) from None

    if not passwords.MIN_LENGTH <= len(password) <= passwords.MAX_LENGTH:
        raise click.ClickException(
            f"The password needs {passwords.MIN_LENGTH} to {passwords.MAX_LENGTH} characters"
        )
    try:
        found = accounts.reset_password(load_settings(), username, SecretStr(password))
    except OperationalError as error:
        raise click.ClickException(f"The database cannot be reached: {error.orig}") from None
    if not found:
        raise click.ClickException(f"There is no user named {username}")
    click.echo(f"The password for {username} was changed")
