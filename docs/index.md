---
title: BastNexus Documentation
description: Welcome and overview of the project
audience:
  - users
  - contributors
tags:
  - overview
  - getting-started
---

# BastNexus Documentation

BastNexus is a self-hosted game library that launches your games. It can list your Steam, Epic and GOG games, and start them through each store's launcher.

- [Architecture](architecture.md): what it will do, how launching and store sync work, and the roadmap
- [Contributing](https://github.com/endavis/bastnexus/blob/main/.github/CONTRIBUTING.md)

## Documentation Sections

### For Users

- **[Install the Server](getting-started/server.md)** - Docker Compose, Kubernetes, backups and updates
- **[Accounts](usage/accounts.md)** - Setting up the first admin, adding people, and lost passwords
- **[Library](usage/library.md)** - Finding and starting games, and fixing wrong matches
- **[IGDB](usage/igdb.md)** - Covers, release years, genres, summaries and better matching
- **[Steam](usage/steam.md)** - Setting up Steam, connecting an account, and who sees which games
- **[Epic](usage/epic.md)** - Connecting an Epic Games account
- **[GOG](usage/gog.md)** - Connecting a GOG account
- **[Usage Guide](usage/basics.md)** - Development tasks, releases and troubleshooting
- **[CLI Guide](usage/cli.md)** - The `bastnexus` command
- **[API Reference](reference/api.md)** - The REST API and Python modules

### For Contributors

- **[Installation](getting-started/installation.md)** - Setting up the source code
- **[Contributing Guide](https://github.com/endavis/pyproject-template/blob/main/.github/CONTRIBUTING.md)** - Development workflow, coding standards, and best practices (**source of truth**)
- **[Code of Conduct](https://github.com/endavis/pyproject-template/blob/main/.github/CODE_OF_CONDUCT.md)** - Community guidelines
- **[AI First 5 Minutes](development/ai/first-5-minutes.md)** - Narrative walkthrough of the AI agent workflow (primary agent: Claude Code)
- **[AI Agent Setup](development/AI_SETUP.md)** - Setup guide for AI coding assistants (Claude Code is the primary agent; Copilot, Codex and Antigravity have narrower roles)

### Tooling roles

The template layers a small runtime package, a heavier set of development tools, and `doit` as the dev task runner. Knowing which tool belongs to which audience prevents the most common architectural mistake: treating `doit` as if it were the application's user-facing CLI. See [Tooling Roles and Architectural Boundaries](development/tooling-roles.md) for the full breakdown.

## Support

- **Issues:** [GitHub Issues](https://github.com/endavis/pyproject-template/issues)
- **Discussions:** [GitHub Discussions](https://github.com/endavis/pyproject-template/discussions)
- **Security:** See [SECURITY.md](https://github.com/endavis/pyproject-template/blob/main/.github/SECURITY.md)

## License

This project is licensed under the GNU Affero General Public License, version 3 or later (AGPL-3.0-or-later) - see the [LICENSE](https://github.com/endavis/bastnexus/blob/main/LICENSE) file for details.
