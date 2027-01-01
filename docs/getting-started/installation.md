---
title: Installation Guide
description: How to install and set up your project
audience:
  - users
  - contributors
tags:
  - getting-started
  - setup
---

# Installation Guide

> **Setting up from the template?** See the [New Project Setup](../template/new-project.md) guide instead.

## Requirements

- Python 3.15 or higher
- uv

## Install a Release

No release exists yet. The server will be installed as a container image or with Helm, and the agent from the Python package attached to a GitHub release. See the [architecture document](../architecture.md#13-deployment).

## Install from Source

### Clone the Repository

```bash
git clone https://github.com/endavis/bastnexus.git
cd bastnexus
```

### Install in Development Mode

```bash
# Creates .venv and installs the project, editable, with every extra from uv.lock
uv sync --all-extras --dev
```

The development tools, `doit` included, live in the `dev` and `security` extras, and a plain
`uv sync` uninstalls them. Every sync after this first one is `doit install_dev`, which runs the
same command.

## Optional Dependencies

The development setup above installs both extras:

- `dev` - the test, lint, type-check, docs and release tools, `doit` among them
- `security` - `pip-audit`, `bandit` and the other security tools

## Verify Installation

Check that the package is installed correctly:

```python
import bastnexus
print(bastnexus.__version__)
```

Or from the command line (if CLI is available):

```bash
package-cli --version
```

## Upgrading

### From Source

```bash
cd bastnexus
git pull
doit install_dev
```

## Uninstallation

```bash
pip uninstall bastnexus
```

## Troubleshooting

### Python Version Issues

Ensure you're using Python 3.15 or higher:

```bash
python --version
```

### Wrong Python in the Project Environment

The project pins its Python version in `.python-version`, and uv builds `.venv` on that version. `python --version` reports whichever `python` comes first on your `PATH`, which may not be the project's. Setting `UV_PYTHON` overrides `.python-version`, which is how CI makes uv use the Python version it set up.

```bash
# Check the version .venv runs; --no-sync keeps uv from rebuilding it first
uv run --no-sync python --version

# Install the pinned version, if uv doesn't have it yet
uv python install

# Rebuild .venv on the pinned version, with the dev tools
uv sync --all-extras --dev
```

`uv sync` replaces a `.venv` built on a different version. `.python-version` is tracked, so change it only when the project moves to a new Python version.

### Virtual Environment Issues

If you encounter issues, try creating a fresh virtual environment:

```bash
rm -rf .venv
uv venv
source .venv/bin/activate
uv sync --all-extras --dev
```

### Permission Errors

If you get permission errors, use a virtual environment instead of installing globally:

```bash
uv venv
source .venv/bin/activate
uv sync --all-extras --dev
```

## Next Steps

- Read the [Usage Guide](../usage/basics.md) to learn how to use the package
- Check the [API Reference](../reference/api.md) for detailed documentation
- See [Examples](../examples/README.md) for usage examples
