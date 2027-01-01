"""Phase 0 prototype: do store launch links work on this PC?

Finds installed Steam, Epic and GOG games, then serves a local page with buttons
that try each way of launching them. Standard library only. Throwaway code.

    python launch_test.py          # on the gaming PC (Windows)
    python launch_test.py --demo   # fake games, launches nothing, any OS
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import secrets
import subprocess
import sys
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

RESULTS = Path(__file__).with_name("results.json")
VERDICTS = ("game started", "only opened the client", "nothing happened")


@dataclass
class Test:
    label: str
    uri: str = ""  # opened by the browser, or by this script when direct is True
    command: str = ""  # a Windows command line
    direct: bool = False


@dataclass
class Game:
    store: str
    name: str
    tests: list[Test]


def steam_game(appid: str, name: str) -> Game:
    uri = f"steam://rungameid/{appid}"
    return Game("Steam", name, [Test("Browser link", uri), Test("Agent-style", uri, direct=True)])


def epic_game(namespace: str, item: str, app: str, name: str) -> Game:
    def uri(target: str) -> str:
        return f"com.epicgames.launcher://apps/{target}?action=launch&silent=true"

    full = uri("%3A".join(quote(part, safe="") for part in (namespace, item, app)))
    return Game(
        "Epic",
        name,
        [
            Test("Browser link", full),
            Test("Browser link, app name only", uri(quote(app, safe=""))),
            Test("Agent-style", full, direct=True),
        ],
    )


def gog_game(game_id: str, name: str, path: str, client: str | None) -> Game:
    tests = [Test("Browser link (expected: page only)", f"goggalaxy://openGameView/{game_id}")]
    if client:
        # Same quoting as Playnite: only the path value is quoted.
        command = f'"{client}" /command=runGame /gameId={game_id} /path="{path}"'
        tests.append(Test("Agent-style", command=command, direct=True))
    return Game("GOG", name, tests)


def vdf_values(text: str, key: str) -> list[str]:
    """Return every value of a key in Valve's text format."""
    found = re.findall(rf'"{re.escape(key)}"\s+"((?:[^"\\]|\\.)*)"', text, re.IGNORECASE)
    return [re.sub(r"\\(.)", r"\1", value) for value in found]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def steam_games(root: Path) -> list[Game]:
    libraries = {root}
    index = root / "steamapps" / "libraryfolders.vdf"
    if index.exists():
        libraries |= {Path(p) for p in vdf_values(read(index), "path")}
    games: dict[str, Game] = {}
    for library in libraries:
        for manifest in (library / "steamapps").glob("appmanifest_*.acf"):
            text = read(manifest)
            ids, names = vdf_values(text, "appid"), vdf_values(text, "name")
            # 228980 is Steam's shared redistributables, not a game.
            if ids and names and ids[0].isdigit() and ids[0] != "228980":
                games[ids[0]] = steam_game(ids[0], names[0])
    return list(games.values())


def epic_games(manifests: Path) -> list[Game]:
    games = []
    for item in manifests.glob("*.item"):
        try:
            data = json.loads(read(item))
            app = data["AppName"]
            if data.get("MainGameAppName") not in (None, "", app):
                continue  # DLC
            name = data.get("DisplayName") or app
            games.append(epic_game(data["CatalogNamespace"], data["CatalogItemId"], app, name))
        except (ValueError, KeyError) as error:
            print(f"  skipped {item.name}: {error!r}")
    return games


def epic_v2_games(index: Path, known: set[str]) -> list[Game]:
    """Games from the newer per-user Epic launcher (com.epicgames.eglv2)."""
    import winreg

    if not index.exists():
        print(f"  Epic new launcher list: not found")
        return []
    games = []
    uninstall = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    for line in read(index).splitlines():
        try:
            data = json.loads(line) if line.strip() else None
            if not isinstance(data, dict) or "artifactId" not in data:
                continue  # blank or header line
            app = data["artifactId"]
            if not data.get("complete"):
                print(f"  skipped incomplete Epic install {app}")
                continue
            name = None
            for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                name = name or reg_value(root, rf"{uninstall}\EpicGames-{app}", "DisplayName")
            name = name or app
            if name in known:
                continue  # already found in the old manifests folder
            games.append(epic_game(data["namespace"], data["itemId"], app, name))
        except (ValueError, KeyError, TypeError) as error:
            print(f"  skipped installations.jsonl line: {error!r}")
    print(f"  Epic new launcher list: {len(games)} game(s) from {index.name}")
    return games


def reg_value(root: int, key: str, name: str) -> str | None:
    import winreg

    try:
        with winreg.OpenKey(root, key) as handle:
            return str(winreg.QueryValueEx(handle, name)[0])
    except OSError:
        return None


def gog_games() -> list[Game]:
    import winreg

    base = r"SOFTWARE\WOW6432Node\GOG.com"
    folder = reg_value(winreg.HKEY_LOCAL_MACHINE, rf"{base}\GalaxyClient\paths", "client")
    exe = Path(folder) / "GalaxyClient.exe" if folder else None
    client = str(exe) if exe and exe.exists() else None
    print(f"  GOG Galaxy: {client or 'not found'}")
    games = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"{base}\Games") as handle:
            ids = [winreg.EnumKey(handle, i) for i in range(winreg.QueryInfoKey(handle)[0])]
    except OSError:
        return []
    for game_id in ids:
        key = rf"{base}\Games\{game_id}"
        if reg_value(winreg.HKEY_LOCAL_MACHINE, key, "dependsOn"):
            continue  # DLC
        name = reg_value(winreg.HKEY_LOCAL_MACHINE, key, "gameName") or game_id
        path = reg_value(winreg.HKEY_LOCAL_MACHINE, key, "path") or ""
        if game_id.isdigit():
            games.append(gog_game(game_id, name, path, client))
    return games


def find_games() -> list[Game]:
    import winreg

    for scheme in ("steam", "com.epicgames.launcher", "goggalaxy"):
        handler = reg_value(winreg.HKEY_CLASSES_ROOT, rf"{scheme}\shell\open\command", "")
        print(f"  {scheme}:// handler: {handler or 'NOT REGISTERED'}")
    steam = reg_value(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath")
    data = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    epic = epic_games(data / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests")
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    index = local / "com.epicgames.eglv2" / "installations.jsonl"
    epic += epic_v2_games(index, {game.name for game in epic})
    return [
        *(steam_games(Path(steam)) if steam else []),
        *epic,
        *gog_games(),
    ]


def demo_games() -> list[Game]:
    return [
        steam_game("620", "Demo: Steam <game>"),
        epic_game("demo-ns", "demo-item", "DemoApp", "Demo: Epic game"),
        gog_game("1234567890", "Demo: GOG game", r"C:\Games\Demo", r"C:\GalaxyClient.exe"),
    ]


PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Launch test</title>
<style>
body{font:18px system-ui;margin:0 auto;padding:16px;max-width:1000px;background:#15171c;color:#eee}
section{background:#20242c;border-radius:10px;padding:12px 16px;margin:12px 0}
h2{font-size:20px;margin:4px 0}.test{border-top:1px solid #3a404c;padding:12px 0}
a.go,button{font:inherit;display:inline-block;margin:4px 6px 4px 0;padding:10px 14px;border:0;
border-radius:8px;background:#39414f;color:#fff;text-decoration:none;cursor:pointer}
.go{background:#2563eb!important}.picked{background:#15803d!important}
input{font:inherit;padding:10px;width:100%;box-sizing:border-box}
</style><h1>Launch test</h1>
<p>Try one or two games per store. Close the game between tests, then record what happened.
Also try once with the store client fully closed first.</p>
<input id="q" placeholder="Filter games" aria-label="Filter games"><p id="msg" role="status"></p>
__BODY__
<script>
const token="__TOKEN__", msg=document.getElementById("msg");
async function post(path,data){
  const r=await fetch(path,{method:"POST",headers:{"X-Token":token},body:JSON.stringify(data)});
  msg.textContent=await r.text(); return r.ok}
document.addEventListener("click",async e=>{const b=e.target;
  if(b.dataset.launch) post("/launch",{id:b.dataset.launch});
  if(b.dataset.verdict){
    const ok=await post("/result",{id:b.parentElement.dataset.id,verdict:b.dataset.verdict});
    if(ok) for(const x of b.parentElement.querySelectorAll("[data-verdict]"))
      x.classList.toggle("picked",x===b)}});
document.getElementById("q").addEventListener("input",e=>{const q=e.target.value.toLowerCase();
  for(const s of document.querySelectorAll("section"))
    s.hidden=!s.dataset.name.includes(q)});
</script></html>"""


def render(games: list[Game], token: str) -> str:
    parts = []
    for g, game in enumerate(games):
        title = html.escape(f"{game.store}: {game.name}")
        parts.append(f'<section data-name="{title.lower()}"><h2>{title}</h2>')
        for t, test in enumerate(game.tests):
            key, label = f"{g}-{t}", html.escape(test.label)
            if test.direct:
                go = f'<button class="go" data-launch="{key}">{label}</button>'
            else:
                go = f'<a class="go" href="{html.escape(test.uri)}">{label}</a>'
            marks = "".join(f'<button data-verdict="{v}">{v}</button>' for v in VERDICTS)
            parts.append(f'<div class="test" data-id="{key}">{go}<br>{marks}</div>')
        parts.append("</section>")
    body = "".join(parts) or "<p>No installed games found. See the terminal output.</p>"
    return PAGE.replace("__TOKEN__", token).replace("__BODY__", body)


def make_server(games: list[Game], port: int, demo: bool) -> ThreadingHTTPServer:
    token = secrets.token_urlsafe(16)
    results: dict[str, dict[str, str]] = {}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status: int, text: str, kind: str = "text/plain") -> None:
            data = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def local(self) -> bool:
            # Rejects other sites reaching this server through DNS rebinding.
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_address[1]}"

        def do_GET(self) -> None:
            if not self.local() or self.path != "/":
                self.reply(404, "Not found")
                return
            self.reply(200, render(games, token), "text/html")

        def do_POST(self) -> None:
            if not self.local() or self.headers.get("X-Token") != token:
                self.reply(403, "Forbidden")
                return
            try:
                data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                g, t = (int(n) for n in data["id"].split("-"))
                if g < 0 or t < 0:
                    raise IndexError
                game, test = games[g], games[g].tests[t]
            except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                self.reply(400, "Bad request")
                return
            if self.path == "/launch" and test.direct:
                self.launch(test)
            elif self.path == "/result" and data.get("verdict") in VERDICTS:
                results[data["id"]] = {
                    "store": game.store,
                    "game": game.name,
                    "test": test.label,
                    "result": data["verdict"],
                    "browser": self.headers.get("User-Agent", ""),
                    "time": datetime.now().isoformat(timespec="seconds"),
                }
                output = json.dumps(list(results.values()), indent=2)
                RESULTS.write_text(output, encoding="utf-8")
                self.reply(200, f"Saved to {RESULTS}")
            else:
                self.reply(400, "Bad request")

        def launch(self, test: Test) -> None:
            if demo:
                self.reply(200, f"Demo, not launched: {test.command or test.uri}")
                return
            try:
                if test.command:
                    subprocess.Popen(test.command)
                else:
                    os.startfile(test.uri)
            except OSError as error:
                self.reply(500, f"Failed: {error}")
                return
            self.reply(200, "Sent to the store client")

        def log_message(self, *args: object) -> None:
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Test store launch links on this PC.")
    parser.add_argument("--demo", action="store_true", help="fake games, launch nothing")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not args.demo and sys.platform != "win32":
        sys.exit("Run this on the Windows gaming PC, or use --demo.")
    print("Looking for games...")
    games = demo_games() if args.demo else find_games()
    games.sort(key=lambda game: (game.store, game.name.lower()))
    for store in ("Steam", "Epic", "GOG"):
        print(f"  {store}: {sum(game.store == store for game in games)} installed")
    if RESULTS.exists():
        backup = RESULTS.with_name(f"results-{datetime.now():%Y%m%d-%H%M%S}.json")
        RESULTS.rename(backup)
        print(f"  Earlier results kept as {backup.name}")
    url = f"http://127.0.0.1:{args.port}/"
    server = make_server(games, args.port, args.demo)
    print(f"Open {url}  (Ctrl+C to stop)")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
