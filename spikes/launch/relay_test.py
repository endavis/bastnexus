"""Phase 0 prototype 2: launch through a server, on the PC you are browsing from.

Standard library only. Throwaway code. The agent needs launch_test_modified.py beside it.

    python relay_test.py server                                   # on the homelab machine
    python relay_test.py agent http://SERVER:8766 --code CODE     # on the gaming PC
    python relay_test.py agent ... --demo                         # fake games, launches nothing

Long polling stands in for the planned WebSocket: the agent dials out either way.
Plain HTTP with a pairing code: run it on a trusted LAN and stop it afterwards.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import platform
import queue
import secrets
import subprocess
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

RESULTS = Path(__file__).with_name("relay-results.json")
VERDICTS = (
    "started in front",
    "started behind other windows",
    "only opened the client",
    "nothing happened",
    "started on the WRONG PC",
)
POLL_SECONDS = 20
ACK_SECONDS = 8
MAX_BODY = 1_000_000

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Relay test</title>
<style>
body{font:18px system-ui;margin:0 auto;padding:16px;max-width:1000px;background:#15171c;color:#eee}
section{background:#20242c;border-radius:10px;padding:12px 16px;margin:12px 0}
h2{font-size:20px;margin:4px 0}
button{font:inherit;margin:4px 6px 4px 0;padding:10px 14px;border:0;border-radius:8px;
background:#39414f;color:#fff;cursor:pointer}
[data-play]{background:#2563eb}.picked{background:#15803d}
#msg{position:sticky;top:0;background:#15171c;padding:8px 0;min-height:1.5em}
input{font:inherit;padding:10px;width:100%;box-sizing:border-box}
</style><h1>Relay test</h1>__BODY__
<script>
const msg=document.getElementById("msg");
async function post(path,data){
  const r=await fetch(path,{method:"POST",headers:{"X-Relay":"1"},body:JSON.stringify(data)});
  msg.textContent=await r.text(); return r.ok}
document.addEventListener("click",async e=>{const b=e.target, s=b.closest("section");
  if(b.dataset.play!==undefined){msg.textContent="Sending...";post("/launch",{game:s.dataset.id})}
  if(b.dataset.verdict&&await post("/result",{game:s.dataset.id,verdict:b.dataset.verdict}))
    for(const x of s.querySelectorAll("[data-verdict]")) x.classList.toggle("picked",x===b)});
document.getElementById("q")?.addEventListener("input",e=>{const q=e.target.value.toLowerCase();
  for(const s of document.querySelectorAll("section")) s.hidden=!s.dataset.name.includes(q)});
</script></html>"""


class Device:
    def __init__(self, name: str, games: dict[str, str]) -> None:
        self.name = name
        self.games = games
        self.token = secrets.token_urlsafe(24)
        self.commands: queue.Queue[dict[str, str]] = queue.Queue()
        self.waiting: dict[str, tuple[threading.Event, list[str]]] = {}
        self.seen = 0.0

    def online(self) -> bool:
        return time.monotonic() - self.seen < POLL_SECONDS + 5


class State:
    def __init__(self, code: str) -> None:
        self.code = code
        self.devices: dict[str, Device] = {}
        self.links: dict[str, tuple[str, float]] = {}  # one-time token -> device, expiry
        self.browsers: dict[str, str] = {}  # cookie -> device
        self.results: list[dict[str, str]] = []
        self.lock = threading.Lock()


def render(device: Device | None) -> str:
    if device is None:
        return PAGE.replace(
            "__BODY__",
            '<p id="msg"></p><p><b>This browser is not linked to a PC.</b> '
            "The real app would offer store links here.</p>",
        )
    marks = "".join(f'<button data-verdict="{v}">{v}</button>' for v in VERDICTS)
    parts = [
        f"<p>This PC: <b>{html.escape(device.name)}</b> "
        f"({'online' if device.online() else 'OFFLINE'})</p>"
        '<input id="q" placeholder="Filter games" aria-label="Filter games">'
        '<p id="msg" role="status"></p>'
    ]
    for key, title in device.games.items():
        safe = html.escape(title)
        parts.append(
            f'<section data-id="{html.escape(key)}" data-name="{safe.lower()}"><h2>{safe}</h2>'
            f"<button data-play>Play on this PC</button><br>{marks}</section>"
        )
    return PAGE.replace("__BODY__", "".join(parts))


def make_server(host: str, port: int, state: State) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def reply(self, status: int, text: str, kind: str = "text/plain", **extra: str) -> None:
            data = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            for name, value in extra.items():
                self.send_header(name.replace("_", "-"), value)
            self.end_headers()
            self.wfile.write(data)

        def browser_device(self) -> Device | None:
            try:
                cookie = SimpleCookie(self.headers.get("Cookie", "")).get("relay_device")
            except CookieError:
                return None
            return state.devices.get(state.browsers.get(cookie.value, "")) if cookie else None

        def agent_device(self) -> tuple[str, Device] | None:
            sent = self.headers.get("Authorization", "").removeprefix("Bearer ").encode()
            for key, device in list(state.devices.items()):
                if secrets.compare_digest(sent, device.token.encode()):
                    return key, device
            return None

        def do_GET(self) -> None:
            url = urlsplit(self.path)
            if url.path == "/":
                self.reply(200, render(self.browser_device()), "text/html")
            elif url.path == "/open":
                link = parse_qs(url.query).get("t", [""])[0]
                with state.lock:
                    device_id, expires = state.links.pop(link, ("", 0.0))
                if time.monotonic() > expires:
                    self.reply(403, "This link was already used or has expired.")
                    return
                cookie = secrets.token_urlsafe(24)
                state.browsers[cookie] = device_id
                self.reply(
                    303,
                    "",
                    Location="/",
                    Set_Cookie=f"relay_device={cookie}; HttpOnly; SameSite=Lax; Path=/",
                )
            else:
                self.reply(404, "Not found")

        def do_POST(self) -> None:
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 <= size <= MAX_BODY:
                    raise ValueError("size")
                data = json.loads(self.rfile.read(size) or b"{}")
                if not isinstance(data, dict):
                    raise ValueError("not an object")
                if self.path == "/agent/register":
                    self.register(data)
                elif self.path.startswith("/agent/"):
                    self.agent(data)
                else:
                    self.browser(data)
            except (ValueError, KeyError, TypeError, AttributeError):
                self.reply(400, "Bad request")

        def register(self, data: dict) -> None:
            if not secrets.compare_digest(str(data.get("code", "")).encode(), state.code.encode()):
                self.reply(403, "Wrong pairing code")
                return
            games = {str(k): str(v) for k, v in data["games"].items()}
            device = Device(str(data["name"]), games)
            state.devices[str(data["device"])] = device
            print(f"Agent connected: {device.name}, {len(games)} games", flush=True)
            self.reply(200, device.token)

        def agent(self, data: dict) -> None:
            found = self.agent_device()
            if not found:
                self.reply(401, "Unknown agent")
                return
            key, device = found
            device.seen = time.monotonic()
            if self.path == "/agent/link":
                link = secrets.token_urlsafe(24)
                state.links[link] = (key, time.monotonic() + 60)
                self.reply(200, link)
            elif self.path == "/agent/poll":
                try:
                    command = device.commands.get(timeout=POLL_SECONDS)
                except queue.Empty:
                    command = {}
                device.seen = time.monotonic()
                # A launch the browser has stopped waiting for must not happen later.
                if command and command["id"] not in device.waiting:
                    command = {}
                self.reply(200, json.dumps(command), "application/json")
            elif self.path == "/agent/ack":
                waiter = device.waiting.get(data["id"])
                if waiter:
                    waiter[1].append(str(data["status"]))
                    waiter[0].set()
                self.reply(200, "ok")
            else:
                self.reply(404, "Not found")

        def browser(self, data: dict) -> None:
            device = self.browser_device()
            # The custom header stops other sites from posting here with the cookie.
            if device is None or self.headers.get("X-Relay") != "1":
                self.reply(403, "This browser is not linked to a PC")
                return
            game = data["game"]
            if game not in device.games:
                self.reply(400, "Unknown game")
            elif self.path == "/launch":
                self.launch(device, game)
            elif self.path == "/result" and data.get("verdict") in VERDICTS:
                with state.lock:
                    state.results.append(
                        {
                            "device": device.name,
                            "game": device.games[game],
                            "result": data["verdict"],
                            "browser": self.headers.get("User-Agent", ""),
                            "time": datetime.now().isoformat(timespec="seconds"),
                        }
                    )
                    RESULTS.write_text(json.dumps(state.results, indent=2), encoding="utf-8")
                self.reply(200, "Result saved on the server")
            else:
                self.reply(400, "Bad request")

        def launch(self, device: Device, game: str) -> None:
            if not device.online():
                self.reply(503, "The agent on this PC is offline")
                return
            command, done, status = secrets.token_hex(8), threading.Event(), []
            device.waiting[command] = (done, status)
            start = time.monotonic()
            device.commands.put({"id": command, "game": game})
            done.wait(ACK_SECONDS)
            device.waiting.pop(command, None)
            took = f"{(time.monotonic() - start) * 1000:.0f} ms"
            print(f"{device.name}: {device.games[game]}: {status or 'no answer'} {took}", flush=True)
            if status:
                self.reply(200, f"{device.name}: {status[0]} ({took})")
            else:
                self.reply(504, "The agent did not answer")

        def log_message(self, *args: object) -> None:
            pass

    return ThreadingHTTPServer((host, port), Handler)


def call(url: str, data: dict, token: str = "") -> str:
    request = urllib.request.Request(
        url, json.dumps(data).encode(), {"Authorization": f"Bearer {token}"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=POLL_SECONDS + 10) as response:
        return response.read().decode()


def run_agent(server: str, code: str, name: str, demo: bool, open_browser: bool) -> None:
    import launch_test_modified as detect

    found = detect.demo_games() if demo else detect.find_games()
    # The server only ever sends a key from this table, never a link or a command.
    games = {}
    for game in sorted(found, key=lambda g: (g.store, g.name.lower())):
        direct = next((test for test in game.tests if test.direct), None)
        if direct:
            games[secrets.token_hex(6)] = (f"{game.store}: {game.name}", direct)
    device = secrets.token_hex(16)  # random, so dual-boot systems stay separate

    def register() -> str:
        titles = {key: title for key, (title, _) in games.items()}
        return call(
            f"{server}/agent/register",
            {"code": code, "device": device, "name": name, "games": titles},
        )

    def launch(key: str) -> str:
        if key not in games:
            return "refused: unknown game"
        title, test = games[key]
        print(f"Launching {title}", flush=True)
        if demo:
            return "demo, not launched"
        try:
            if test.command:
                subprocess.Popen(test.command)
            else:
                os.startfile(test.uri)
        except OSError as error:
            return f"failed: {error}"
        return "sent to the store client"

    try:
        token = register()
    except urllib.error.HTTPError as error:
        raise SystemExit(f"Server refused the agent: {error.read().decode()}") from None
    except OSError as error:
        raise SystemExit(f"Cannot reach {server}: {error}") from None
    print(f"Connected as {name} with {len(games)} games. Ctrl+C to stop.", flush=True)
    link = f"{server}/open?t={call(f'{server}/agent/link', {}, token)}"
    if open_browser:
        webbrowser.open(link)
    else:
        print(f"One-time link: {link}", flush=True)
    while True:
        try:
            command = json.loads(call(f"{server}/agent/poll", {}, token))
            if command:
                ack = {"id": command["id"], "status": launch(command["game"])}
                call(f"{server}/agent/ack", ack, token)
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise SystemExit("The server restarted. Start the agent again.") from None
            print(f"Server error {error.code}, retrying", flush=True)
            time.sleep(3)
        except OSError as error:
            print(f"Connection lost ({error}), retrying", flush=True)
            time.sleep(3)


def main() -> None:
    parser = argparse.ArgumentParser(description="Test launching through a server.")
    commands = parser.add_subparsers(dest="mode", required=True)
    serve = commands.add_parser("server")
    serve.add_argument("--host", default="0.0.0.0")
    serve.add_argument("--port", type=int, default=8766)
    agent = commands.add_parser("agent")
    agent.add_argument("server", help="for example http://192.168.1.10:8766")
    agent.add_argument("--code", required=True)
    agent.add_argument("--name", default=f"{platform.node()} ({platform.system()})")
    agent.add_argument("--demo", action="store_true", help="fake games, launch nothing")
    agent.add_argument("--no-browser", action="store_true", help="print the link instead")
    args = parser.parse_args()
    try:
        if args.mode == "agent":
            server = args.server.rstrip("/")
            run_agent(server, args.code, args.name, args.demo, not args.no_browser)
            return
        if RESULTS.exists():
            RESULTS.rename(RESULTS.with_name(f"relay-results-{datetime.now():%Y%m%d-%H%M%S}.json"))
        state = State(secrets.token_hex(6))
        httpd = make_server(args.host, args.port, state)
        print(f"Listening on port {args.port}. Pairing code: {state.code}", flush=True)
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
