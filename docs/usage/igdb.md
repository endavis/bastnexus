---
title: IGDB
description: Adding covers, release years, genres and summaries, and better matching, with IGDB
audience:
  - users
  - administrators
tags:
  - igdb
  - library
  - usage
---

# IGDB

[IGDB](https://www.igdb.com) is an online game database that belongs to Twitch. With it, BastNexus shows each game's cover, release year, genres and a summary, and [joins games](library.md#games-in-several-stores) that stores name differently. It is optional: without it, games show the pictures of their stores and have no details.

## Set it up

An admin does this once for everyone. It is free for non-commercial use.

1. Turn on two-factor authentication for your Twitch account, which Twitch requires.
2. In the [Twitch developer console](https://dev.twitch.tv/console/apps), register an application. Choose any name, `https://localhost` as the redirect URL, any category, and the client type **Confidential**.
3. Open the application, copy its **Client ID**, and make a **New Secret**.
4. Enter both in BastNexus under **Settings**, where you also see how many games IGDB knows.

The secret is encrypted with [`BASTNEXUS_SECRET_KEY`](steam.md) and never shown again.

## What it does

Games are looked up in the background, soon after they first appear and then every 30 days. Steam and GOG games are found by their store's ID, and all others by title. If several games fit, BastNexus doesn't guess, and the game has no details and shows its store's picture.

Games that admins [separated](library.md#fix-a-match) stay separate, and two entries from the same store are never joined automatically.

## What IGDB learns

Your server sends the titles and store IDs of the games in its library, including those from private accounts. It never sends who owns them.

Your server also fetches the covers, and keeps them. Browsers get them from your server, and never contact IGDB or the stores for them.

Removing the app under **Settings** stops this. Details that were found stay.
