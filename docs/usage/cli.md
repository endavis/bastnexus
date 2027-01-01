---
title: CLI Guide
description: The bastnexus command, and how to add to it
audience:
  - users
  - contributors
tags:
  - cli
  - usage
---

# CLI Guide

The `bastnexus` command runs the server. It is not `doit`, which is only for developing BastNexus; see
[Tooling Roles and Architectural Boundaries](../development/tooling-roles.md).

| Command | Purpose |
| --- | --- |
| `bastnexus server` | Run the web server. `--host` and `--port` set the address, `127.0.0.1:8000` by default |
| `bastnexus reset-password <username>` | Set a [forgotten password](accounts.md#forgotten-passwords) |
| `bastnexus generate-key` | Make a key for the [`BASTNEXUS_SECRET_KEY` setting](steam.md#set-up-the-server) |
| `bastnexus --version` | Show the version |

`server` and `reset-password` need the `server` extra. Add `--help` to any command for its options. In a checkout,
put `uv run` in front.

## Adding a command

The command is built with [click](https://click.palletsprojects.com/), for the reasons in
[ADR-9014](../decisions/9014-use-click-for-application-cli.md). Every command is in
`src/bastnexus/cli.py`, as a function decorated with `@main.command()`.

- **Keep the logic elsewhere.** `reset-password` checks its input and prints the result, while
  `bastnexus.server.accounts` changes the password.
- **Import server modules inside the function.** The agent is installed without them, and the command
  must still start.
- **Raise `click.ClickException` for errors people can fix.** It prints the message and exits with 1.
- **Test with click's `CliRunner`,** as `tests/test_cli.py` and `tests/server/test_reset_password.py` do:
  the normal case, each option and each error.
