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

BastNexus is a self-hosted game library that launches your games. It has just been started and has accounts, but no game features yet.

- [Architecture](architecture.md): what it will do, how launching and store sync work, and the roadmap
- [Contributing](https://github.com/endavis/bastnexus/blob/main/.github/CONTRIBUTING.md)

The usage guides and examples still describe the sample code that came with the project template.

## Documentation Sections

### For Users

- **[Installation](getting-started/installation.md)** - How to install the package
- **[Accounts](usage/accounts.md)** - Setting up the first admin, adding people, and lost passwords
- **[Usage Guide](usage/basics.md)** - How to use the package
- **[CLI Guide](usage/cli.md)** - Command-line interface reference and how to add subcommands
- **[API Reference](reference/api.md)** - Complete API documentation

### For Contributors

- **[Contributing Guide](https://github.com/endavis/pyproject-template/blob/main/.github/CONTRIBUTING.md)** - Development workflow, coding standards, and best practices (**source of truth**)
- **[Code of Conduct](https://github.com/endavis/pyproject-template/blob/main/.github/CODE_OF_CONDUCT.md)** - Community guidelines
- **[Add a Feature Walkthrough](examples/add-a-feature.md)** - End-to-end example of adding a module, CLI subcommand, tests, and docs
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
