---
title: API Reference
description: The REST API and the Python modules
audience:
  - contributors
tags:
  - api
  - reference
---

# API Reference

## REST API

A running server describes its own API: open `/api/docs` in a browser, which also
links to the OpenAPI document. Every request that changes something needs an `X-BastNexus` header, with any
value; see [Security](../architecture.md#11-security).

## Python modules

BastNexus is an application, not a library, so its Python modules can change in any release.

### Logging

::: bastnexus.logging
    options:
      show_root_heading: true
      show_root_full_path: true

To show another module here, add its name the same way. Docstrings follow the
[Docstring Standards](../development/coding-standards.md#docstring-standards).
