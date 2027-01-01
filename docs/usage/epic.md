---
title: Epic
description: Connecting an Epic Games account, and what to do when Epic signs BastNexus out
audience:
  - users
tags:
  - epic
  - usage
---

# Epic

BastNexus lists the games in your Epic Games account, and starts them through Epic's launcher on the PC you are browsing from. Who sees them, and how to hide them, works [as for Steam](steam.md#who-sees-your-games).

Epic has no official way for other programs to do this. BastNexus makes the same requests as Epic's launcher, as Legendary, Heroic and Playnite do, so a change at Epic can break it until BastNexus is updated.

## Connect your account

The server needs its [encryption key](steam.md#set-up-the-server) first. The Steam key isn't needed.

1. On the **Stores** page, choose **Sign in at Epic**. It opens Epic's own website.
2. After signing in, you see a short block of text. Copy all of it. It gives access to your Epic account, so don't share it.
3. Paste it on the **Stores** page within a few minutes and choose **Connect Epic**.

The first sync looks up every title separately, so it can take a few minutes. Later ones only look up new games, and run every 6 hours.

Most add-ons and soundtracks are left out, and so are games that Epic only has for phones. Games that need the EA app or Ubisoft Connect are included, and Epic starts them through it. Playnite skips those by default, so its count can be lower.

## Connect again

BastNexus renews its sign-in at every sync. If the **Stores** page says that Epic no longer accepts it, follow the same steps again. Your library stays as it was in the meantime. This happens if the server was off for very long, if you signed out everywhere at Epic, or if the server's encryption key changed.

**Disconnect** removes the games from the library and signs BastNexus out at Epic.
