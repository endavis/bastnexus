"""Tests for the bastnexus command-line interface."""

import pytest
from click.testing import CliRunner

from bastnexus import __version__
from bastnexus.cli import main


def test_help_lists_the_commands() -> None:
    result = CliRunner().invoke(main, ["--help"])

    assert result.exit_code == 0
    assert "server" in result.output
    assert "reset-password" in result.output
    assert "generate-key" in result.output


@pytest.mark.parametrize("command", [[], ["server"]])
def test_help_has_a_short_option(command: list[str]) -> None:
    long_result = CliRunner().invoke(main, [*command, "--help"])
    short_result = CliRunner().invoke(main, [*command, "-h"])

    assert short_result.exit_code == 0
    assert short_result.output == long_result.output


def test_version_option() -> None:
    """--version prints the installed package version."""
    result = CliRunner().invoke(main, ["--version"])

    assert result.exit_code == 0
    assert __version__ in result.output
