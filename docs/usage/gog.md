---
title: GOG
description: Connecting a GOG account, and why its games need one more click
audience:
  - users
tags:
  - gog
  - usage
---

# GOG

BastNexus lists the games in your GOG account, and opens them in GOG Galaxy on the PC you are browsing from. Who sees them, and how to hide them, works [as for Steam](steam.md#who-sees-your-games).

GOG has no official way for other programs to do this. BastNexus makes the same requests as GOG Galaxy and GOG's website, so a change at GOG can break it until BastNexus is updated.

## Connect your account

The server needs its [encryption key](steam.md#set-up-the-server) first. The Steam key isn't needed.

1. On the **Stores** page, choose **Sign in at GOG**. It opens GOG's own website.
2. After signing in, you end on an empty page. Copy its whole address from the address bar. It gives access to your GOG account, so don't share it.
3. Paste it on the **Stores** page within a few minutes and choose **Connect GOG**.

Your games sync right away, and then every 6 hours. Films are left out, and so are games that you have hidden at GOG.

If the **Stores** page says that GOG no longer accepts the sign-in, follow the same steps again. Your library stays as it was in the meantime.

**Disconnect** removes the games and the saved sign-in from BastNexus. GOG has no known way to end the sign-in on its side, so it ends by itself later.

## Open a game

The button says **Open** instead of Play, because GOG Galaxy can't be told to start a game from a link. It shows the game's page, and you press Play there. The planned [agent](../architecture.md#42-with-the-agent) will start GOG games directly.
