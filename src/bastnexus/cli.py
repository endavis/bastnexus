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
        raise click.ClickException(
            "The server is not installed. Install it with: uv tool install 'bastnexus[server]'"
        ) from None

    uvicorn.run("bastnexus.server.app:create_app", factory=True, host=host, port=port)
