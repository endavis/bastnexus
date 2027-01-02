---
title: Architecture
description: What BastNexus does, how launching, store sync and the agent work, and the roadmap
audience:
  - contributors
tags:
  - architecture
  - design
---

# Architecture

**Status:** Draft 4, 2027-01-01. The prototypes in `spikes/` passed on Windows. The project skeleton exists; no Phase 1 feature does yet.
**Name:** BastNexus, a self-hosted game library that launches your games.

Decisions marked **[chosen]** were made by the project owner. Those marked **[proposed]** are defaults picked while writing this document and can still be changed cheaply.

## 1. What this is

A self-hosted web game library for a household. It shows everything you own in one place and lets you play it from the computer you are browsing on:

- **Store games** (Steam, Epic, GOG): synced from your accounts and launched through the client installed on your PC.
- **DRM-free games**: stored on the server, then downloaded and installed.
- **ROMs**: stored on the server, then played in the browser or in an emulator on your PC.

### Goals

- Useful with nothing installed on the PC, and better with the optional agent.
- Windows, Linux desktop and Linux handheld (Bazzite, SteamOS) clients.
- Multiple users, each with their own store accounts, playtime, favorites and saves.
- Installs with Docker Compose or Helm.
- Keeps working when a store changes its unofficial API: the library stays usable and only syncing stops.

### Non-goals

- Downloading or bypassing DRM on store games. The store clients handle those.
- Supplying ROMs, BIOS files or games.
- Game streaming (Sunshine/Moonlight already do this).
- Direct exposure to the public internet. LAN or VPN access is assumed.
- Collection tracking such as physical copies, loans or price alerts.
- macOS clients, for now.

## 2. Decisions

| Area | Decision | |
|---|---|---|
| Launching | Store links, plus an optional local agent | [chosen] |
| Clients | Windows, Linux desktop, handhelds running Bazzite or SteamOS | [chosen] |
| Users | Multi-user household | [chosen] |
| Scope | Standalone app that reuses components such as EmulatorJS | [chosen] |
| Store sync | Server syncs all three stores; agent reports local installs | [chosen] |
| File storage | App-managed library | [chosen] |
| Stack | Python server and agent; React + TypeScript UI | [chosen] |
| Project base | `pyproject-template`, trimmed and extended for web | [chosen] |
| Test order | Windows first, then Bazzite or SteamOS on the same Legion Go 2 | [chosen] |
| Sign-in | Local accounts and OIDC; LAN/VPN | [chosen] |
| Database | PostgreSQL only | [chosen] |
| Saves | Browser saves synced from the start; native later | [chosen] |
| First release | Store library + launch | [chosen] |
| Kubernetes | Helm chart | [chosen] |
| Homelab deployment | InfraFoundry installs the Helm chart | [chosen] |
| Agent connection | Agent dials out to the server | [proposed] |
| Background jobs | Tasks inside the server; no job queue until something needs one | [chosen] |
| License | AGPL-3.0-or-later | [chosen] |
| Name | BastNexus (`bastnexus` in code, images and charts) | [chosen] |

## 3. System overview

```mermaid
flowchart LR
  subgraph PC["Gaming PC"]
    B[Browser]
    A["Agent (optional)"]
    C["Steam / Epic / GOG / Heroic"]
    E["Emulators, DRM-free games"]
  end
  subgraph Lab["Homelab"]
    S["Server: API, web UI, jobs"]
    DB[(PostgreSQL)]
    F[("Library files")]
  end
  X["Steam, Epic, GOG, IGDB, SteamGridDB"]

  B -- "HTTPS" --> S
  B -. "store link" .-> C
  A -- "outbound WebSocket" --> S
  A --> C
  A --> E
  S --> DB
  S --> F
  S --> X
```

There are two programs:

- **Server:** one Python application in one container. It serves the API and the built React UI, and runs background jobs.
- **Agent:** a small Python program on each gaming PC, running in the user's desktop session.

## 4. Launching

This is the hardest part of the project. A web page cannot see which programs are installed, and it cannot tell whether a store link worked.

### 4.1 Without the agent: store links

The browser opens a link that the installed client has registered.

| Store | Link | Result |
|---|---|---|
| Steam | `steam://rungameid/<appid>` | Launches |
| Steam | `steam://install/<appid>` | Opens the install prompt |
| Epic (Windows) | `com.epicgames.launcher://apps/<namespace>%3A<catalogItemId>%3A<appName>?action=launch&silent=true` | Launches |
| GOG Galaxy (Windows) | `goggalaxy://openGameView/<gameId>` | **Opens the game's page only**; you then click Play |
| Epic via Heroic | `heroic://launch?appName=<appName>&runner=legendary` | Launches |
| GOG via Heroic | `heroic://launch?appName=<gameId>&runner=gog` | Launches |

Consequences:

- Epic sync should save all three IDs (namespace, catalog item and app name). The app name alone also worked in testing, but the full form is what Playnite uses.
- Each browser needs a setting for its preferred client per store. The defaults are the official clients on Windows and Heroic on Linux.
- The UI says "Sent to Steam", never "Running", and offers help if nothing happened.
- The browser asks for permission on every store link until the user ticks "Always allow". Chromium browsers show that checkbox only on HTTPS pages (and `localhost`), so over plain HTTP they ask every time. Seen in Edge on 2027-01-01. Launches through the agent never ask.
- The server builds links only from validated store IDs, never from free text.

#### Tested on Windows

Tested 2027-01-01 on a Legion Go 2 with Windows 11 and Edge, one game per store. Each result was the same with the store client running and fully closed. Full report: `spikes/launch/launch-test-report.md`.

| Store | Browser link | Direct launch, as the agent would do it |
|---|---|---|
| Steam | Game started | Game started |
| Epic | Game started | Game started |
| GOG | Opened the game's page, as expected | Game started |

- **GOG is the one store that needs the agent** for one-click launching.
- **Windows may open behind the browser.** Epic did this in two of three direct launches: once with its client running, and once through the server prototype. A GOG link also did it once. The UI should mention it, and the agent should try to bring the game forward.
- Not covered: other browsers, launch times and more than one game per store.

### 4.2 With the agent

The agent adds:

- installed or not installed status, per PC
- direct GOG Galaxy launch, using `GalaxyClient.exe /command=runGame /gameId=<id> /path="<dir>"`
- DRM-free downloads, installs and launches
- native emulator launches
- running status and playtime for games it can follow

### 4.3 How the browser reaches the agent

**Decision [proposed]:** the agent opens an outbound WebSocket to the server, and launch requests go browser → server → agent.

The alternative is for the page to call `http://127.0.0.1:<port>` directly. Chrome is progressively restricting such requests through Local Network Access permission prompts, and HTTPS pages calling plain HTTP add mixed-content problems. Dialing out avoids both and opens no port on the PC. The cost is that agent launches need the server to be reachable, but the page came from there anyway.

### 4.4 Which PC is "this" PC?

The server must know which agent shares a machine with the browser, or Play could start a game in another room.

1. The user chooses **Open library** in the agent.
2. The agent gets a one-time token from the server and opens the default browser with it.
3. The server checks that the browser's signed-in user owns that device, then sets a long-lived device cookie in that browser.
4. Play now targets that device.

**Tested 2027-01-01** with `spikes/launch/relay_test.py`: on the Legion Go 2, launching through the server started one game from each store, and a browser that hadn't been linked was recognized as such. The prototype used long polling instead of a WebSocket. Two agents at once were tested only with fake games on Linux, so a second real PC is still [to verify](#still-to-verify).

A browser without the cookie uses store links. Launching on a *different* PC is possible through an explicit device menu, but is never the default.

### 4.5 Choosing a launch method

1. If the device's agent is online and supports this copy, use the agent.
2. Otherwise, if it is a store copy, use a store link.
3. Otherwise, if it is a ROM on a supported system, offer browser play.
4. Otherwise, offer a download.

If a user owns several copies of a game, the order is: installed copy, then the user's preferred store, then ask.

## 5. Agent

- **Runs as the logged-in user**, not as a system service, because it must start graphical programs. It starts at login on Windows and through a systemd user unit on Linux.
- **Small interface:** pair, open library, pause and quit. Everything else is in the web UI.
- **Pairing:** the agent shows a short code, and the user approves it in the web UI. The agent then receives its own revocable token.
- **Detection:** reads local data from Steam, Epic, GOG Galaxy and Heroic. Each source is a separate module, so one failure does not affect the others.
- **Epic has two local formats.** The older launcher writes `.item` files under `%PROGRAMDATA%\Epic\EpicGamesLauncher\Data\Manifests`. The newer per-user launcher on the test PC uses `%LOCALAPPDATA%\com.epicgames.eglv2\installations.jsonl` instead. The agent must read both, and must report "can't read Epic's data" rather than "0 games" when it finds neither.
- **Protocol:** versioned JSON messages. The server refuses incompatible agents with a clear "update required" message.
- **Installing:** with uv, from the package attached to a GitHub release. The web UI shows the exact command for the server's own version, so the two always match. uv supplies Python and installs into the user's home folder. Bundled `.exe` files are avoided for now because they are large and often trigger antivirus warnings.

  ```bash
  uv tool install "bastnexus[agent] @ https://github.com/endavis/bastnexus/releases/download/v<version>/bastnexus-<version>-py3-none-any.whl"
  ```
- **No PyPI.** A shorter command would be its only benefit. It can be added later if people outside the household want it.
- **Updates:** v1 only reports that a new version exists.
- **Replaceable:** the protocol is plain JSON with a published schema, so the agent alone could be rewritten in Go if a polished installer is needed later.

### Security rules

The agent can start programs, so a compromised server could try to misuse it.

- It accepts a fixed set of commands such as `launch(copy_id)` and `install(package_id)`. There is no "run this command" message.
- Store launches are built on the agent from validated IDs.
- Downloaded files are checked against their SHA-256 hash.
- The first time a DRM-free game or changed launch setting would run, the agent asks for approval **on that PC**.
- Installs go only into folders chosen on that PC.

Hashes catch corruption, not a malicious server or a bad upload, which is why the local approval exists.

### Dual-boot PCs

The main test machine, a Legion Go 2, will eventually dual-boot Windows and Bazzite or SteamOS.

- **Each operating system is its own device,** with its own agent, token, installed games and launch profiles. A game installed in Windows is not assumed to be playable in Linux.
- **Devices can be grouped** under one name, such as "Legion Go 2", so the UI shows one PC and which system is running.
- **Pairing happens once per system.** Each has its own browser, so the device cookie points to the right agent without extra work.
- **An offline system keeps its last known list,** shown as "Installed in Windows". The app never tries to reboot into the other system.
- **Never identify a device by hardware ID,** because both systems would report the same one. The agent creates a random ID when it is installed.

### Bazzite, SteamOS and Game Mode

- **Desktop Mode** behaves like any Linux desktop.
- **Game Mode** needs a prototype. It expects games to be started through Steam, so the likely answer is for the agent to add non-Steam games as Steam shortcuts.
- The agent must install without changing the read-only system partition.
- The web UI should be usable with a gamepad and at 1280×800.

## 6. Store sync

Each store implements one Python interface: connect, refresh credentials and list owned games.

| Store | Connecting | Notes |
|---|---|---|
| Steam | Sign in through Steam to prove the account; the server uses one admin-provided Web API key | Official `GetOwnedGames` API with playtime. The profile's game details must be visible to the key. |
| Epic | Sign in at Epic, then paste the `authorizationCode` text back | Unofficial. Same approach as Legendary and Heroic. |
| GOG | Sign in at GOG, then paste the final page's address back | Unofficial. Same approach as Heroic and gogdl. |

The paste step is awkward, but these stores do not let a self-hosted site receive the login redirect. VideoGameTrackarr uses the same method. The agent could automate it later.

**Tested 2027-01-01** with one real account per store (`spikes/login/login_test.py`):

| | Steam | Epic | GOG |
|---|---|---|---|
| Games listed | 650 | 620, plus 48 DLC | 285 |
| Matches the store's own total | Yes | Epic gives no total | Yes |
| Includes the game used in the launch test | Yes | Yes | Yes |
| Renewed without signing in again | Not needed | Yes | Yes |
| Access token lasts | Not needed | 36 hours | 1 hour |
| Refresh token lasts | Not needed | About 1 year | Not stated by GOG |

- **Epic needs one catalog request per item for titles,** so the answers are saved in `epic_items` and only new items are looked up later. An interrupted first sync continues where it stopped.
- **GOG's playtime** comes from the statistics page of its website, and is optional: a sync works without it. Tested 2027-01-01 with a real account: 285 games, matching GOG's total, with playtime. GOG has no known way to end a sign-in, so disconnecting only deletes it here.
- **What counts as an Epic game** follows Playnite's rules: no Unreal Engine assets, private test items, soundtracks or add-ons, except add-ons that start on their own. Games only for phones are left out too. Unlike Playnite by default, games that Epic starts through the EA app or Ubisoft Connect are kept. Playtime comes from the launcher's own service, as in Playnite.
- **A renewal can replace the refresh token** (the prototype did not check whether it did). Whatever comes back is saved before it is used, and one account never syncs twice at once.
- **Epic's count was checked against Playnite.** The prototype's 620 counted Windows and Mac entries separately and included phone games. By the rules for what counts as a game, there are 577: the 568 that Playnite lists, plus 9 EA and Ubisoft games that it skips.
- Matching totals show the lists are complete by the store's own count. They don't prove every expected game is there, so the UI should show per-store counts that are easy to compare with Playnite.

**Rules**

- Sync runs on a schedule and on demand, with one job per account. An account is due 6 hours after its last sync, or 1 hour after a failed one.
- A failed or partial sync never removes games. Neither does one that suddenly returns an empty library. A copy is marked "no longer owned" only after a complete, successful sync.
- Expired logins show a "Reconnect" notice while the existing library keeps working.
- Refresh tokens are encrypted (see [Security](#11-security)).
- Legendary and gogdl are both Python, so try reusing their sign-in and listing code before writing our own. Either way it sits behind our store interface.

## 7. Matching and metadata

**First, by title alone.** This needs no outside service, so it works on every server. Games from different stores are joined when their titles have the same letters and digits. Capitals, accents, spaces, punctuation and trademark signs are ignored. Words such as "GOTY", "Remastered" or "Definitive" are **never** ignored, because they are often separate games.

- In doubt, games stay apart: when the title fits several games, when that game already has an entry from the same store, or when one store lists the title twice. A missed match is easier to notice and fix than a wrong one.
- Each store entry is matched once, when it first appears. Admins can join and separate games for everyone, and syncs never undo that.
- A joined game still shows only the store copies that the viewer may see.

**Then, IGDB** for details and for matches that titles miss, and SteamGridDB for artwork. Both are optional and need free credentials from the admin. IGDB is free for non-commercial use, limited to 4 requests per second, and requires a Twitch developer app. It allows storing its data, and even prefers that. Entries are looked up by:

1. The store ID in IGDB's external game IDs. This works for Steam and GOG. IGDB's IDs for Epic are none of the three in Epic's library.
2. The title, by the same rule as above, including other names that IGDB lists. Only if exactly one computer game has it, or exactly one that the store sells.
3. For ROMs, a file hash lookup if a suitable database is chosen, then the cleaned file name.
4. A choice by hand.

Entries from different stores that are the same IGDB game are joined, except those that an admin separated. Two entries from one store are never joined automatically. Details are refreshed every 30 days.

Games that IGDB doesn't know still appear, under their store or file name, and still launch. Manual matches and edits are never overwritten by a refresh. If IGDB has no cover, or isn't set up, they show the store's own picture: Steam's library picture or else its wide one, GOG's box art, or Epic's box art. Only Epic needs a signed-in user for that, so its syncs remember the addresses.

Covers are fetched once and kept in the database, so browsers never contact IGDB or a store for them. They are small, mostly under 100 KB, and this way they need no volume and are part of every backup.

## 8. Data model

The key point is to keep *the game*, *owning it*, *having files for it* and *having it installed* separate.

| Table | Meaning | Scope |
|---|---|---|
| `users`, `identities`, `sessions` | People and sign-in methods | |
| `store_accounts` | A connected Steam, Epic or GOG account with encrypted tokens | User |
| `store_games` | A game as one store sells it, with its store IDs and name there. Belongs to one of `games` | Household |
| `epic_items` | What Epic's catalog says about each item | Household |
| `server_secrets` | The server's own secrets, such as the Steam key, encrypted | Household |
| `games` | One title, whichever stores sell it | Household |
| `igdb_games` | What IGDB says about a game | Household |
| `covers` | Cover images from IGDB and the stores | Household |
| `store_copies` | Ownership of a store's game, with playtime | Store account |
| `packages` | A hosted DRM-free game or ROM | Household |
| `package_files` | Files in a package: path, size, SHA-256, role (installer, patch, disc, extra) | Household |
| `platforms`, `bios_files` | Emulated systems and their BIOS files | Household |
| `devices` | A paired agent | User |
| `installations` | A copy or package installed on a device | Device |
| `launch_profiles` | How to run a package, by operating system or emulator | Household, with device overrides |
| `play_sessions` | Playtime, with its source | User |
| `user_games` | Favorite, hidden, status, rating, notes | User |
| `collections` | Custom lists | User, optionally shared |
| `saves` | Versioned save files and states | User |

Playtime reported by Steam is a running total, while agent sessions are individual records. They are stored separately and **not added together** for the same copy, which would count hours twice.

**Visibility:** everyone in the household can see which games others own, but can launch only their own copies. Each connected store account can be made private, which hides its games from everyone else, admins included.

## 9. Files

### 9.1 Layout

The app owns this folder. Names stay readable so the files remain useful without the app.

```text
/data
├── library/
│   ├── games/<title>-<id>/        # DRM-free
│   │   ├── package.json           # manifest for recovery
│   │   └── files/
│   └── roms/<platform>/<title>-<id>/
├── bios/<platform>/
├── saves/<user-id>/<package-id>/
├── media/                         # larger artwork, can be rebuilt
├── uploads/                       # incomplete uploads
└── import/                        # drop folder for bulk import
```

`uploads/` and `library/` should share a filesystem so that finishing an upload is an atomic rename.

### 9.2 Adding files

- **Web upload:** resumable, using the tus protocol, because installers can be tens of gigabytes.
- **Import folder:** copy existing files to `/data/import`, then review and confirm in the UI. This is the practical route for a large existing collection. Files move only after confirmation.
- **GOG installers (later):** let the server fetch your own offline installers from GOG, as VideoGameTrackarr does.

Files are hashed on arrival, duplicates are flagged, and deletions go to a trash folder with a retention period. Multi-part installers and multi-disc games stay together as one package.

### 9.3 Downloads

Downloads support HTTP range requests, so browsers and the agent can resume. Without the agent, the user downloads and runs the installer. With it, the agent downloads, verifies, starts the installer and records the installed location.

Fully silent installs are not promised, because installers vary too much. Running Windows DRM-free games on Linux needs Proton or Wine; `umu-launcher` is the candidate, in a later phase.

## 10. Emulation

### 10.1 In the browser

- **EmulatorJS**, pinned to a release and served from our own container rather than its public CDN.
- It runs on a dedicated `/play/<id>` page. Only that page sends the `Cross-Origin-Opener-Policy: same-origin` and `Cross-Origin-Embedder-Policy: require-corp` headers needed for threaded cores, so they can't break the rest of the site.
- Threaded cores also need **HTTPS**. Other cores should work without it.
- Heavier systems depend on the player's PC. The UI recommends the native emulator where browser play is poor.

### 10.2 Saves

1. When play starts, the page loads the user's newest save.
2. EmulatorJS reports changes through `EJS_onSaveUpdate` and `EJS_onSaveState`, and the page uploads them.
3. Each upload names the version it was based on. If a newer one exists, both are kept and the user chooses.
4. The last 10 versions are kept [proposed].

In-game saves and save states are stored separately. States are tied to the emulator core and version that made them, so that information is recorded too.

### 10.3 On the PC

The agent downloads the ROM to a size-limited cache and starts the emulator using a launch profile. RetroArch comes first because it covers many systems on both platforms; standalone emulators follow as extra profiles. Save sync for native emulators is a later phase.

## 11. Security

- **Sign-in:** local accounts with Argon2id password hashes, plus optional OIDC with PKCE (Authentik, Authelia, Keycloak). OIDC accounts are linked by issuer and subject, not by email alone.
- **First admin:** created on a setup page that asks for a one-time code from the server's log, so nobody else on the network can claim a new server.
- **Guessing passwords:** after 10 attempts for one username within 5 minutes, more are refused. The count is per username, because behind a proxy every visitor can have the same address.
- **Recovery:** `bastnexus reset-password` on the server sets a new password. Local admin login can also stay enabled, so an identity provider outage doesn't lock everyone out.
- **Roles:** `admin` manages users, settings and files. `member` plays, downloads and manages their own data. Upload rights are granted separately.
- **Sessions:** server-side, in `HttpOnly`, `SameSite=Lax` cookies. They end 30 days after the last use, and only a hash of each is stored. For CSRF protection, every change must carry an `X-BastNexus` header. A browser won't let another website send it, and unlike comparing addresses, this needs no proxy settings. It matters especially for launch requests.
- **Store tokens:** encrypted with AES-256-GCM using a key from the environment or a Kubernetes Secret, never the database. They are never sent to the browser or logged. If the key is lost, users reconnect their stores. The Steam Web API key is kept the same way.
- **Steam sign-in:** the server confirms each answer with Steam. An answer works once, within 15 minutes, and only for the user who started it, so nobody can attach their Steam account to someone else.
- **Uploads:** names are sanitized, paths are generated by the server, and files are served as downloads so uploaded HTML cannot run on the site.
- **Containers:** non-root user, read-only root filesystem, and no added capabilities.

HTTPS through your reverse proxy is recommended everywhere. It is required for threaded browser emulation, and for the browser to remember that it may open store links.

## 12. Server design

- **API:** REST under `/api/v1`, described by OpenAPI, with the TypeScript client generated from it.
- **Live updates:** server-sent events to the browser; WebSocket to agents.
- **Framework:** FastAPI with Pydantic models.
- **Database access:** SQLAlchemy, with Alembic migrations. The server applies them when it starts, and an advisory lock stops two instances from migrating at once. If the database is down, the server keeps trying and reports that it isn't ready.
- **Jobs:** syncs run as tasks inside the server, which keeps the time of each account's last try in the database. There is only one server and a sync can always be repeated, so an interrupted one simply runs again after a restart. A job queue such as Procrastinate would add a package, tables and perhaps a second process. Decide on one in Phase 3, when hashing large files has to run outside the web process so it can't stall requests.
- **Search:** PostgreSQL full-text and trigram search.
- **UI:** React, TypeScript, Vite and TanStack Query, built into static files that the server serves.
- **Python version:** one version, 3.15, for both server and agent.

One repository and one Python package, with `server` and `agent` extras so the agent doesn't install server dependencies. Both share the message definitions.

```text
src/bastnexus/
  server/            # accounts, settings, the three stores and a library matched by title exist so far
    api/  auth/  library/  matching/  metadata/
    stores/{steam,epic,gog}/
    files/  emulation/  devices/
  agent/{detect,launch,install}/
  protocol/          # messages shared by server and agent
web/                 # React app
deploy/{compose,helm}/
spikes/              # throwaway prototypes
tests/  docs/
```

### Project base

The project was created from [pyproject-template](https://github.com/endavis/pyproject-template) at commit `7accfe9`.

- **Keep:** uv, doit, ruff, mypy, pytest, the merge gate, release tooling and AI agent rules.
- **Drop:** macOS CI and the multi-version Python matrix. Windows CI stays for the agent.
- **Add:** frontend lint, type checks and tests, a PostgreSQL test service, container builds and Helm chart tests.

Web additions stay in this repository. They move into the template only if a second web project needs them.

### License

BastNexus is AGPL-3.0-or-later. EmulatorJS, Legendary and gogdl are GPL-3.0, so their code can be combined with it. The template is MIT, which AGPL projects can include.

- `LICENSE` is listed in `.config/pyproject_template/sync-exclude.toml`, so template syncs don't bring the MIT text back.
- The `add-dependency` skill accepts GPL-3.0 and AGPL-3.0 dependencies, unlike the template's.

## 13. Deployment

One image, for `amd64` (`arm64` can be added when someone needs it), published to GitHub Container Registry. Configuration uses environment variables, and secrets can also be read from files.

### Docker Compose

Two services, `server` and `postgres`, with one volume each. The library volume can be a NAS mount. PostgreSQL's data should stay on local storage.

### Helm

- A `Deployment` with **one replica** and the `Recreate` strategy.
- `/data` can be a new volume claim, an existing claim, or an NFS share mounted directly by server and path. The chart gets this in Phase 3, when the app first stores files.
- The Service can be `ClusterIP` or `NodePort`, with an optional Ingress. Gateway API routes can be added later. Proxies need WebSocket support, long timeouts and large request bodies.
- Database: an external PostgreSQL is recommended (for example, CloudNativePG). An optional bundled single instance suits small installs.
- Secrets come from an existing Secret. The chart does not generate random keys, because tools that re-render charts, such as Argo CD, can replace them and make stored tokens unreadable.
- Startup, readiness and liveness probes. Readiness checks the database; liveness does not, so a database outage won't cause restart loops.
- Published as an OCI chart in the same registry.

Several replicas would need shared storage and message routing between the instance holding an agent's connection and the one receiving the click. PostgreSQL `LISTEN/NOTIFY` could do the routing, but a household doesn't need it.

### InfraFoundry

The maintainer's homelab is managed with [InfraFoundry](https://github.com/endavis/infrafoundry), so it is the first deployment target to test. It stays optional: this repository publishes a standard image and chart, and nothing in the app depends on InfraFoundry. This section is based on InfraFoundry commit `6136f7d`.

InfraFoundry's Kubernetes provider installs Helm charts through Terraform and accepts `oci://` charts. A package in the private config repo would look roughly like this. These values match the chart in `deploy/helm/bastnexus`, which has not been run on a cluster or published yet.

```yaml
resources:
  - provider: kubernetes
    type: namespaces
    name: bastnexus
    config:
      name: bastnexus

  - provider: kubernetes
    type: secrets
    name: bastnexus-secrets
    config:
      namespace: bastnexus
      string_data_secrets:          # read from SOPS
        database-password: bastnexus.database_password
        secret-key: bastnexus.secret_key

  - provider: kubernetes
    type: helm_releases
    name: bastnexus
    config:
      chart: oci://ghcr.io/endavis/charts/bastnexus
      version: "0.1.0"
      namespace: bastnexus
      wait: true
      depends_on:
        - kubernetes_namespace.bastnexus
        - kubernetes_secret.bastnexus_secrets
      values:
        existingSecret: bastnexus-secrets
        service:
          type: NodePort
          nodePort: 30800
        postgresql:
          bundled: true
```

What this means for the chart:

- **NodePort is needed.** On Proxmox, the `k3s-cluster` blueprint turns off Traefik and ServiceLB by default, so there is no ingress controller. The `reverse-proxy` blueprint (Caddy with a Let's Encrypt certificate) can send HTTPS traffic to the NodePort. That also provides the HTTPS that threaded emulation needs.
- **NFS must work without a separate PersistentVolume.** InfraFoundry applies every `manifests` resource *after* all Helm releases. With `wait: true`, a volume declared that way would deadlock: Helm waits for the pod, and the pod waits for the volume. Mounting NFS directly in the pod avoids this.
- **The same ordering affects CloudNativePG.** A database `Cluster` is also a manifest, so it can't be created before this release in the same run. Start with the bundled PostgreSQL, or apply the database separately first.
- **k3s's `local-path` storage** suits PostgreSQL but not a large library, because the files would sit on one VM's disk.
- **Secrets also land in Terraform state**, as InfraFoundry's documentation notes, so that state must be protected.

**Backup limitation:** `foundry provider kubernetes restore` only accepts workloads declared directly in the package. It rejects a workload that exists only inside a Helm chart. Backups can still run as an InfraFoundry `cronjobs` resource without a `restore:` block, with a documented manual restore. A better long-term fix is adding Helm workload support to InfraFoundry.

**Where the package lives [proposed]:** begin with a package in the private config repo. Once the chart is stable, turn it into a `bastnexus` blueprint in the InfraFoundry repository, like the existing `minio` one.

For the Docker route, the `service-vm` blueprint can create the VM. Installing Docker and starting Compose would need an extra step.

### Backups

Back up PostgreSQL with `pg_dump`, not by copying its live files. Also back up `/data` (except `media/` and `uploads/`) and the encryption key.

### Operations

Structured JSON logs, a Prometheus `/metrics` endpoint, and a job history page in the UI.

## 14. Similar projects

Based on each project's README, and some docs, as of 2026-12-31. "Not described" means the text I read did not mention it.

| Project | License | Strength | What we take from it |
|---|---|---|---|
| [VideoGameTrackarr](https://github.com/wwwescape/VideoGameTrackarr) | GPL-3.0 | Steam, Epic and GOG sync, GOG installer downloads, browser play with server saves | Paste-back login, careful title matching, review before import. We encrypt store tokens; its docs say it stores them as plain text. |
| [Backlogia](https://github.com/sam1am/backlogia) | MIT | Eleven sources, merges duplicate copies, discovery sections | One entry per game with store badges; random pick |
| [IRI](https://github.com/graynk/iri) | AGPL-3.0 | Family sharing, mobile and gamepad browsing, bulk edit, Steam Deck filters | Family visibility, bulk edit, gamepad navigation, "Install with Steam" |
| [Gameyfin](https://github.com/gameyfin/gameyfin) | AGPL-3.0 | Folder scanning, plugins, OIDC, local artwork cache | Serving all artwork locally; community clients show demand for an agent |
| [Drop](https://github.com/Drop-OSS/drop) | AGPL-3.0 | DRM-free distribution with a desktop client | Client install flow. Now in maintenance mode. |
| [Retrom](https://github.com/JMBeresford/retrom) | GPL-3.0 | Desktop client installs games and launches emulators | Emulator profiles stored on the server, per device |
| [RomM](https://github.com/rommapp/romm) | AGPL-3.0 | ROM management, EmulatorJS, save sync | Benchmark for the ROM features |
| [GameVault](https://github.com/Phalcode/gamevault-backend) | CC BY-NC-SA | DRM-free library with a client | Benchmark for DRM-free; not open source, so no code reuse |

**Where this project differs:** store sync, hosted files, emulation *and* launching on the PC in front of you. None of these READMEs describes all four together. VideoGameTrackarr comes closest, but does not describe a local agent.

**Before writing code, run VideoGameTrackarr for an evening.** If launching is the only thing missing, contributing to it or building a companion agent would be far less work than this project.

## 15. Roadmap

**Phase 0: prototypes.** Test the riskiest assumptions with throwaway code, without the template's workflow:

- **Done, passed:** each store link on Windows, using a Legion Go 2 with Steam, Epic and GOG Galaxy (`spikes/launch/`)
- **Done, passed:** Steam, Epic and GOG sign-in and library listing from Python (`spikes/login/login_test.py`)
- **Done, passed on one PC:** agent launch through the server, including "which PC is this" (`spikes/launch/relay_test.py`)

**Decision point, reached 2027-01-01:** continue. Links, agent launches and store sync all worked on Windows with real accounts. The alternative was to stop and use VideoGameTrackarr.

**Tested 2027-01-02:** Steam links on Ubuntu 26.04 with the normal Steam client. Installed games start. For others, Steam offers to install the game, and Play has to be chosen again afterwards.

Epic and GOG on Linux, Bazzite or SteamOS, and Game Mode are tested once the Legion Go 2 dual-boots. That doesn't block Phase 1. Until then, only Steam on desktop Linux may be advertised.

**Phase 1: store library and launch (first release).** Sign-in, three-store sync, matching, library UI, store links, Compose and Helm, with a tested InfraFoundry package.

**Phase 2: agent.** Pairing, installed status, direct launch and playtime on Windows and Linux.

**Phase 3: DRM-free.** Uploads, import folder, downloads and agent installs.

**Phase 4: ROMs in the browser.** ROM and BIOS management, EmulatorJS and synced saves.

**Phase 5: native emulation and extras.** Emulator profiles, native save sync, Proton support, GOG installer downloads and more stores.

Phases 3 and 4 don't depend on each other and can be swapped.

### Main risks

| Risk | Response |
|---|---|
| Epic or GOG changes its unofficial API | Isolated store modules, a library that works without sync, and clear reconnect messages |
| Store links behave differently by OS or client version | Passed on one Windows PC; let users choose the client per store |
| A store client changes its local files, as Epic's did in the first test | Separate detection modules, a visible warning, and store links that don't depend on detection |
| Scope is large for one maintainer | Each phase is useful alone; Phase 1 needs no agent or file hosting |
| A Python agent is awkward to install for people outside the household | Start with `uv tool install`; rewrite only the agent in Go if needed |

## 16. Open questions

1. **Child accounts.** Are age-rating limits needed?
2. **File library size.** The store libraries hold about 1,550 games before matching duplicates. Roughly how many ROMs and DRM-free installers are there, and how many terabytes? This affects import design and storage advice.
3. **ROM systems.** Which matter most? This decides how much browser play can cover.
4. **Homelab target.** Is the cluster InfraFoundry's Proxmox k3s blueprint with its defaults? Will the library sit on an NFS share, and will HTTPS come from the `reverse-proxy` blueprint?

### Still to verify

- How long a GOG sign-in keeps renewing when the server has been off for weeks.
- **Two real PCs at once.** With games installed and the agent running on both, Play in each browser must start the game only on its own PC. Test before the Phase 2 agent is released.
- Whether the agent can reliably bring a game to the front, Epic games especially.
- Steam links in Flatpak Steam, Bazzite and SteamOS. They work on Windows and with the normal client on Ubuntu 26.04.
- Heroic's exact GOG `appName` value, assumed here to be the GOG product ID.
- SteamGridDB's API terms and endpoints, seen only through third-party client libraries.
- Which EmulatorJS cores need threads or BIOS files.

## References

- Heroic links: [protocol.ts](https://github.com/Heroic-Games-Launcher/HeroicGamesLauncher/blob/main/src/backend/protocol.ts)
- Epic and GOG launch formats: [PlayniteExtensions](https://github.com/JosefNemec/PlayniteExtensions)
- Steam: [IPlayerService](https://partner.steamgames.com/doc/webapi/IPlayerService), [browser protocol](https://developer.valvesoftware.com/wiki/Steam_browser_protocol)
- Store logins: [Legendary](https://github.com/derrod/legendary), [heroic-gogdl](https://github.com/Heroic-Games-Launcher/heroic-gogdl), [unofficial GOG API docs](https://gogapidocs.readthedocs.io/)
- EmulatorJS: [options](https://emulatorjs.org/docs/options)
- Chrome: [Local Network Access](https://developer.chrome.com/blog/local-network-access)
- [IGDB API](https://api-docs.igdb.com/)
