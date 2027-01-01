# Store launch test report

Date: 2027-01-01
Machine: Lenovo Legion Go 2 (as stated by the tester)

## Environment

| Item | Value |
|---|---|
| Windows | Microsoft Windows 11 Home 25H2, build 26200.10251 |
| Python | 3.15.2 (run with `py -3 -u launch_test.py`) |
| Browser | Microsoft Edge 159.0.4402.78 (user agent: `... Chrome/159.0.0.0 Safari/537.36 Edg/159.0.0.0`) |
| Elevation | Not elevated (checked before starting) |
| Script | `launch_test.py` in Downloads, **modified during the test** (see below) |

Games tested:

| Store | Game | Notes |
|---|---|---|
| Steam | CHRONO TRIGGER (appid 613830) | 0.8 GB, starts without its own launcher |
| Epic | Dark Deity | starts `DarkDeity.exe` directly |
| GOG | Heroes of Might and Magic 3 Complete (id 1207658787) | starts `Heroes3.exe` directly |

## Summary

- **Every launch method worked for every store, with the client running and with it fully closed.**
- Steam and Epic: all Browser link and Agent-style buttons started the game.
- GOG: "Browser link (expected: page only)" opened Heroes 3's game page in Galaxy, as intended, in both rounds. **The GOG "Agent-style" button started the game in both rounds**, including from a fully closed Galaxy.
- Browser links always show an Edge "This site is trying to open ..." prompt unless "Always allow" was ticked earlier. Agent-style buttons never show an Edge prompt.
- Window focus wasn't consistent: Epic Agent-style (clients running) started the game behind other windows, and GOG Browser link (clients running) left Galaxy in the background.

## Results

"Clients running" is round 1 (`results-warm.json`). "Clients closed" is round 2 (`results-cold.json`). In round 2 the store's client was fully exited from the system tray before every test, and its process was checked as gone. The one exception is noted on Steam Agent-style.

| Store | Game | Launch method | Clients running | Clients closed | Notes |
|---|---|---|---|---|---|
| Steam | CHRONO TRIGGER | Browser link | game started | game started | Running: Edge prompt "This site is trying to open Steam", clicked Open; "Always allow" was checked (screenshot `images/chrono_browser_link.png`). Closed: **no Edge prompt**, because the "Always allow" choice from round 1 was saved. Steam started, then the game. |
| Steam | CHRONO TRIGGER | Agent-style | game started | game started | Running: foreground, no delay. Closed: tester said "same behavior" as the Browser link (Steam started, game started). **Pre-test process check not done:** clicked before the check; tester reported Steam was exited. |
| Epic | Dark Deity | Browser link | game started | game started | Both rounds: Edge prompt "This site is trying to open Epic Games Launcher", "Always allow" unchecked (screenshot `images/dark_browser_link.png`). Foreground, no delay. |
| Epic | Dark Deity | Browser link, app name only | game started | game started | Both rounds: same Edge prompt, unchecked, foreground, no delay. |
| Epic | Dark Deity | Agent-style | game started | game started | No Edge prompt in either round. **Running: the game started behind other windows.** Closed: foreground. |
| GOG | Heroes of Might and Magic 3 Complete | Browser link (expected: page only) | only opened the client | only opened the client | As intended: opened Heroes 3's game page in Galaxy, no game launch. Edge prompt both rounds, unchecked. Running: **the Galaxy window stayed in the background.** Closed: foreground/background not stated. |
| GOG | Heroes of Might and Magic 3 Complete | **Agent-style** | **game started** | **game started** | No Edge prompt. Running: game started. Closed: Galaxy opened and the game started in the foreground. |

## Problems, changes and gaps

1. **Epic showed 0 games with the original script.** The script only read `C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests`, which doesn't exist on this PC. The installed Epic launcher is the newer per-user build at `C:\Users\<user>\AppData\Local\Epic Games\Launcher`, with its data in `C:\Users\<user>\AppData\Local\com.epicgames.eglv2`. It appears to have replaced the old launcher on 2026-12-20. It keeps its installed-games list in `com.epicgames.eglv2\installations.jsonl` (fields `namespace`, `itemId`, `artifactId`, `dir`, `launchExecutable`, `complete`). Copies of the old `.item` manifests sit in `com.epicgames.eglv2\import-scan\v1-items`.
2. **The script was modified, with the tester's approval.** The original rules said not to edit it; the tester then asked for it to be updated. The change added an `epic_v2_games()` function that reads `installations.jsonl`, takes display names from the `EpicGames-<appName>` uninstall registry entries, skips incomplete installs and names already found in the old manifests folder, and prints one summary line. `find_games()` now adds these games to the Epic list. Nothing else changed. A copy of the original script was kept outside Downloads in a temporary folder. The first, unmodified run was stopped before any test was clicked; its output is below.
3. **Steam prompt behavior in round 2 isn't a true first-time result.** "Always allow" was ticked for `steam://` in round 1. The tester at first remembered it as unchecked, but the screenshot and the missing round 2 prompt show it was saved. A user who has never ticked it will see the Edge prompt every time.
4. **Round 2 Steam Agent-style:** the process check before this test wasn't done (it was clicked before the check). The result rests on the tester's report that Steam had been exited. A check straight afterwards found Steam closed.
5. **Not tested:** other games per store, other browsers, Steam/Epic/GOG Browser links with "Always allow" ticked in a clean state, Epic games from the old-style manifests folder (none exist on this PC), GOG games without a `path`, and launch times (no timings were measured; only "no delay" remarks were recorded).
6. **No errors** came from the script in either run. It was stopped with the tool's stop command, so the terminal output ends at the "Open ..." line.
7. An extra file, `results-20270101-183510.json`, was created in Downloads by the script's own backup when round 2 started. It holds the same round 1 results as `results-warm.json`.

## Terminal output

Usernames in paths are replaced with `<user>`.

### Run 0: original script (stopped before any tests)

```
Looking for games...
  steam:// handler: "C:\Program Files (x86)\Steam\Steam.exe" -- "%1"
  com.epicgames.launcher:// handler: "C:\Users\<user>\AppData\Local\Epic Games\Launcher\EpicGamesLauncher.exe" %1
  goggalaxy:// handler: "C:\Program Files (x86)\GOG Galaxy\GalaxyClient.exe" /urlProtocol="%1"
  GOG Galaxy: C:\Program Files (x86)\GOG Galaxy\GalaxyClient.exe
  Steam: 40 installed
  Epic: 0 installed
  GOG: 3 installed
Open http://127.0.0.1:8765/  (Ctrl+C to stop)
```

### Run 1: clients running (modified script)

```
Looking for games...
  steam:// handler: "C:\Program Files (x86)\Steam\Steam.exe" -- "%1"
  com.epicgames.launcher:// handler: "C:\Users\<user>\AppData\Local\Epic Games\Launcher\EpicGamesLauncher.exe" %1
  goggalaxy:// handler: "C:\Program Files (x86)\GOG Galaxy\GalaxyClient.exe" /urlProtocol="%1"
  Epic new launcher list: 3 game(s) from installations.jsonl
  GOG Galaxy: C:\Program Files (x86)\GOG Galaxy\GalaxyClient.exe
  Steam: 40 installed
  Epic: 3 installed
  GOG: 3 installed
Open http://127.0.0.1:8765/  (Ctrl+C to stop)
```

### Run 2: clients closed (modified script)

```
Looking for games...
  steam:// handler: "C:\Program Files (x86)\Steam\Steam.exe" -- "%1"
  com.epicgames.launcher:// handler: "C:\Users\<user>\AppData\Local\Epic Games\Launcher\EpicGamesLauncher.exe" %1
  goggalaxy:// handler: "C:\Program Files (x86)\GOG Galaxy\GalaxyClient.exe" /urlProtocol="%1"
  Epic new launcher list: 3 game(s) from installations.jsonl
  GOG Galaxy: C:\Program Files (x86)\GOG Galaxy\GalaxyClient.exe
  Steam: 40 installed
  Epic: 3 installed
  GOG: 3 installed
  Earlier results kept as results-20270101-183510.json
Open http://127.0.0.1:8765/  (Ctrl+C to stop)
```
