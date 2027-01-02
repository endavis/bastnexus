---
title: Steam
description: Setting up Steam, connecting an account, and who sees which games
audience:
  - users
tags:
  - steam
  - usage
---

# Steam

BastNexus lists the games in your Steam account, and starts them through Steam on the PC you are browsing from.

## Set up the server

An admin does this once.

1. Make an encryption key: `openssl rand -base64 32`, or `bastnexus generate-key`.
2. Set it as `BASTNEXUS_SECRET_KEY` and restart the server. With Docker Compose, it goes in `.env`. With Helm, add it to your Secret as `secret-key`.
3. Get a free [Steam Web API key](https://steamcommunity.com/dev/apikey). Any domain name works there.
4. Enter the Steam key on the **Settings** page. BastNexus tries it, then saves it encrypted. It is never shown again.

Keep a copy of the encryption key. If it is lost or changed, the library stays, but the Steam key has to be entered again and Epic and GOG accounts connected again.

## Connect your account

Choose **Connect Steam** on the **Stores** page and sign in on Steam's own website. BastNexus never sees your password. A Steam account can be connected to only one user.

Your games sync in the background right away, and then every 6 hours. Choose **Sync** to do it sooner.

- If a sync fails, the library stays as it was, the page says why, and it is tried again after an hour.
- A game that is no longer in your Steam account is marked, not deleted.
- If Steam hides your library, open Steam's Privacy Settings and set "Game details" to Public.

## Play

**Play** opens Steam, which starts the game or offers to install it. BastNexus can't see whether the game started. After installing a game, choose **Play** again to start it. This works on Windows, and on Linux with the normal Steam client.

Your browser asks for permission first. Chrome and Edge offer to remember your answer only if you open BastNexus over HTTPS, so over plain HTTP they ask every time.

## Who sees your games

Everyone with an account here can see which games you own and how long you played them, but can't start them from your copy. To hide them from everyone else, tick **Private** on the **Stores** page. That hides them from admins too, although an admin could still set a new password for your account, or read the database.
