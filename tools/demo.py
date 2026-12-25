"""Start DryDay for a phone: one command, one HTTPS address for the app and the API.

    uv run --env-file .env python -m tools.demo

It builds the web app, starts the API with the app on the same address, and opens a Cloudflare
quick tunnel to it. Anyone with the printed link can use the app until you press Ctrl+C. The link
is new each time.

    uv run python -m tools.demo --build

only builds `web/dist` as the copy for judges, which needs no server: put it on any static host.
"""

from __future__ import annotations

import argparse
import mimetypes
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from api.main import create_app

WEB = Path(__file__).parents[1] / "web"
INSTALL = {
    "npm": "Install Node 22.12 or newer: https://nodejs.org",
    "cloudflared": "On Windows: winget install Cloudflare.cloudflared. Others: "
    "https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/",
}


def need(program: str) -> str:
    """Full path of a program. On Windows npm is `npm.cmd`, which only runs by its full name."""
    path = shutil.which(program)
    if path is None:
        sys.exit(f"{program} is not installed. {INSTALL[program]}")
    return path


def build_web(no_server: bool = False) -> None:
    npm = need("npm")
    if not (WEB / "node_modules").exists():
        subprocess.run([npm, "ci"], cwd=WEB, check=True)
    # "/" makes the app call the address it was opened from.
    # Without a server, the screens that need one say so.
    env = {**os.environ, "VITE_API_URL": "/", "VITE_NO_SERVER": "1" if no_server else ""}
    subprocess.run([npm, "run", "build"], cwd=WEB, env=env, check=True)


def demo_app(dist: Path) -> FastAPI:
    # Windows can have .js registered as plain text, and browsers refuse to run that.
    mimetypes.add_type("text/javascript", ".js")
    app = create_app()
    samples = os.environ.get("DRYDAY_SAMPLES_DIR")
    if samples:  # photos for "Try a sample flood photo", kept out of git and out of the web app
        app.mount("/samples", StaticFiles(directory=samples))
    app.mount("/", StaticFiles(directory=dist, html=True))  # last, so the API routes come first
    return app


def describe(stub: bool, health: dict) -> str:
    if stub:
        return "STUB: every answer is made-up (DRYDAY_STUB=1). Do not film this as a result."
    if not health["maps_loaded"]:
        return "No map is loaded, so there is no street to choose."
    if not health["models_loaded"]:
        return "The models did not load, so every photo will be refused. The log above says why."
    return f"Ready: {health['maps_loaded']} mapped street(s), models loaded."


def tunnel_url(line: str) -> str | None:
    found = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", line)
    return found and found[0]


def run_tunnel(cloudflared: str, port: int, mode: str) -> None:
    """Open the tunnel and print its link. Returns when the tunnel ends."""
    tunnel = subprocess.Popen(
        [cloudflared, "tunnel", "--url", f"http://127.0.0.1:{port}"],
        stderr=subprocess.PIPE, encoding="utf-8", errors="replace",
    )
    url = None
    try:
        for line in tunnel.stderr:  # read to the end, or a full pipe would stop the tunnel
            url = url or tunnel_url(line)
            if "Registered tunnel connection" in line:  # earlier, the link does not work yet
                print(f"\n{mode}\nOpen on the phone: {url}\nPress Ctrl+C to stop.\n", flush=True)
            elif " ERR " in line or "failed" in line:
                print(line.rstrip(), file=sys.stderr, flush=True)
    finally:
        tunnel.terminate()
        tunnel.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description="Start DryDay for a phone over HTTPS")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--build", action="store_true", help="only build web/dist, the copy for judges, then stop")
    args = parser.parse_args()

    if args.build:
        return build_web(no_server=True)
    cloudflared = need("cloudflared")
    build_web()

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))  # so the tunnel is closed then too
    # No access log: its lines would hold the phone's GPS position.
    config = uvicorn.Config(demo_app(WEB / "dist"), host="127.0.0.1", port=args.port, access_log=False)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        # No time limit, because the first start downloads the models.
        while not server.started:
            if not thread.is_alive():
                sys.exit("The API did not start. The log above says why.")
            time.sleep(0.2)
        health = httpx.get(f"http://127.0.0.1:{args.port}/healthz").json()
        run_tunnel(cloudflared, args.port, describe(os.environ.get("DRYDAY_STUB") == "1", health))
        sys.exit("The tunnel ended. Start the demo again to get a new link.")
    except KeyboardInterrupt:
        pass
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)  # uv can pass on the same Ctrl+C twice
        server.should_exit = True
        thread.join(timeout=10)  # it may be busy downloading a model, so don't wait for that


if __name__ == "__main__":
    main()
