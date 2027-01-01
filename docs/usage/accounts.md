---
title: Accounts
description: Setting up the first admin, adding people, and getting back in after a lost password
audience:
  - users
tags:
  - accounts
  - usage
---

# Accounts

Everyone in the household gets their own account. An **admin** manages users. A **member** manages only their own account and stores.

## Set up a new server

A new server has no accounts, so its first page asks you to create an admin. It needs the **setup code** that the server prints in its log, which stops someone else on your network from claiming the server first:

```text
No accounts yet. Open BastNexus and use this setup code: 1a2b-3c4d-5e6f
```

| Installed with | Show the log |
| --- | --- |
| Docker Compose | `docker compose logs server` |
| Helm | `kubectl logs deployment/<release name>` |

The code changes each time the server starts, and stops working once the admin exists.

## Add people

Admins have a **Users** page to add and delete users, change roles and set new passwords. Setting a password for someone signs them out everywhere. The last admin can't be deleted or made a member.

Passwords need at least 10 characters. After 10 attempts with the same username within 5 minutes, more are refused until some of those attempts are 5 minutes old.

## Change your password

Use the **Account** page. Your other browsers are signed out. A sign-in otherwise lasts until 30 days pass without using it.

## Forgotten passwords

An admin can set a new one on the **Users** page. If no admin can sign in, run this where the server runs:

```bash
bastnexus reset-password <username>
```

It asks for the new password.

| Installed with | Command |
| --- | --- |
| Docker Compose | `docker compose exec server bastnexus reset-password <username>` |
| Helm | `kubectl exec -it deployment/<release name> -- bastnexus reset-password <username>` |
