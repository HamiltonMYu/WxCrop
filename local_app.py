"""Single-user local WxCrop: the page and the API in one process, chat through your own model login.

    python local_app.py                 # then open http://127.0.0.1:8200
    python local_app.py --open          # also opens the page in the default browser (the start-wxcrop scripts use this)
    python local_app.py --port 8300
    python local_app.py --backend api   # use OPENAI_API_KEY from .env instead of a subscription

With the default backend ("codex") the chat runs on the Codex CLI of this machine, logged in with
your ChatGPT subscription (`codex login`). Before the server starts this script

  - loads `.env` if there is one (data credentials; no model key is needed),
  - removes OPENAI_API_KEY and CODEX_API_KEY from the process, so nothing is billed to an API key,
  - selects the Codex backend (CROP_CHAT_LLM_BACKEND=codex_cli, CROP_CHAT_USER_SUBSCRIPTION=1),
  - checks `codex login status`. If the CLI is missing or not logged in the app still starts: the maps work, the
    chat is switched off, and the Connections panel of the page shows the steps (no restart after `codex login`).

Optional keys (the free CARTO key of the Light basemap) can be pasted into the Connections panel; they are saved to
`.env` by local_connections.py.

The server listens on 127.0.0.1 only and there is no option to change that: on any other interface
everyone who can reach the port would be spending this one subscription.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
DEFAULT_PORT = 8200


def configure_environment(backend: str) -> None:
    """Set the process environment for the chosen chat backend. Call before importing `api`."""
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env", override=False)
    except ImportError:
        pass
    if backend == "codex":
        for name in ("OPENAI_API_KEY", "CODEX_API_KEY"):
            os.environ.pop(name, None)
        os.environ["CROP_CHAT_LLM_BACKEND"] = "codex_cli"
        os.environ["CROP_CHAT_USER_SUBSCRIPTION"] = "1"
    else:
        os.environ["CROP_CHAT_LLM_BACKEND"] = "openai_api"
        os.environ.pop("CROP_CHAT_USER_SUBSCRIPTION", None)


def codex_login_status() -> tuple[bool, str]:
    """(ready, message) for the Codex CLI and its ChatGPT login."""
    binary = shutil.which("codex")
    if not binary:
        return False, "The codex command was not found. Install the Codex CLI, then run: codex login"
    try:
        result = subprocess.run([binary, "login", "status"], text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        return False, f"Could not run `codex login status`: {error}"
    text = " ".join(((result.stdout or "") + " " + (result.stderr or "")).split())
    if result.returncode == 0 and "logged in using chatgpt" in text.casefold():
        return True, text
    return False, f"Codex is not logged in with a ChatGPT subscription ({text or 'no status'}). Run: codex login"


def status() -> dict:
    """What the page shows about the chat backend of this local install."""
    backend = os.getenv("CROP_CHAT_LLM_BACKEND", "openai_api")
    if backend == "codex_cli":
        from Agents.Codex_CLI_Chat_Backend import CODEX_DEFAULT_MODEL, codex_model_name
        ready, message = codex_login_status()
        return {"mode": "local", "llm_backend": backend, "billing": "your ChatGPT subscription", "model": "" if codex_model_name() == CODEX_DEFAULT_MODEL else codex_model_name(),
                "ready": ready, "message": message}
    return {"mode": "local", "llm_backend": backend, "billing": "the OPENAI_API_KEY in .env", "model": os.getenv("CROP_CHAT_MODEL", "gpt-6-sol"),
            "ready": bool(os.getenv("OPENAI_API_KEY")), "message": "" if os.getenv("OPENAI_API_KEY") else "OPENAI_API_KEY is not set in .env"}


def build_app():
    """The page at /, the API under /api, and /api/local/status."""
    from fastapi import FastAPI
    from fastapi.staticfiles import StaticFiles
    import api

    app = FastAPI(title="WxCrop local", docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def _no_store(request, call_next):   # the page is edited in place; never serve a stale script
        response = await call_next(request)
        if not request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    app.add_api_route("/api/local/status", status, methods=["GET"])
    try:   # optional plug-in: save the key of an optional service from the page (see connections.py)
        import local_connections
        local_connections.register(app, ROOT / ".env")
    except ImportError:
        pass
    app.mount("/api", api.app)
    app.mount("/", StaticFiles(directory=str(ROOT / "web"), html=True), name="web")
    return app


def port_is_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if os.name != "nt":   # as the server does: a port just released by a stopped WxCrop counts as free (on Windows this flag would also accept a port in use)
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((HOST, port))
        except OSError:
            return False
    return True


def wxcrop_is_running(port: int) -> bool:
    """True if the program that holds the port is a local WxCrop (so a second start can simply open its page)."""
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/api/local/status", timeout=3) as reply:
            return json.loads(reply.read().decode("utf-8")).get("mode") == "local"
    except Exception:
        return False


def open_browser(port: int) -> None:
    import webbrowser
    try:
        webbrowser.open(f"http://{HOST}:{port}/")
    except Exception:   # no browser on this machine: the address is printed anyway
        pass


def open_browser_when_ready(port: int, wait_seconds: int = 180) -> None:
    """Open the page once the server accepts connections; runs beside the server."""
    def wait_and_open() -> None:
        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            try:
                with socket.create_connection((HOST, port), timeout=1):
                    break
            except OSError:
                time.sleep(0.4)
        else:
            return
        open_browser(port)
    threading.Thread(target=wait_and_open, name="open-browser", daemon=True).start()


def choose_port(requested: int | None) -> tuple[int | None, str]:
    """(port to serve on, or None when nothing should be started; message). A port the user named is never replaced."""
    preferred = requested or int(os.getenv("WXCROP_LOCAL_PORT", DEFAULT_PORT))
    if port_is_free(preferred):
        return preferred, ""
    if wxcrop_is_running(preferred):
        return None, f"WxCrop is already running at http://{HOST}:{preferred}"
    if requested:
        return None, f"Port {preferred} is used by another program. Choose another one with --port."
    for port in range(preferred + 1, preferred + 20):
        if port_is_free(port):
            return port, f"Port {preferred} is used by another program, so WxCrop uses {port}."
    return None, f"Ports {preferred} to {preferred + 19} are all in use. Choose one with --port."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run WxCrop for one user on this machine.")
    parser.add_argument("--port", type=int, default=None, help=f"default {DEFAULT_PORT}; the next free port is taken if another program holds it")
    parser.add_argument("--open", action="store_true", help="open the page in the default browser once the server is ready")
    parser.add_argument("--backend", choices=["codex", "api"], default="codex",
                        help="codex: your ChatGPT subscription through the Codex CLI (default). api: OPENAI_API_KEY from .env.")
    args = parser.parse_args(argv)
    os.chdir(ROOT)
    port, note = choose_port(args.port)
    if note:
        print(note, file=sys.stderr if port is None else sys.stdout)
    if port is None:
        already = "already running" in note
        if already and args.open:
            open_browser(args.port or int(os.getenv("WXCROP_LOCAL_PORT", DEFAULT_PORT)))
        return 0 if already else 2
    configure_environment(args.backend)
    info = status()
    if info["ready"]:
        print(f"WxCrop local: chat uses {info['billing']} (model {info['model']}).")
    else:   # the maps need no model: start anyway and let the page show how to switch the chat on
        print(f"WxCrop local: the chat is switched off. {info['message']}", file=sys.stderr)
        print("The maps and loss layers work without it. Open Connections on the page for the steps.", file=sys.stderr)
    print(f"Open http://{HOST}:{port}  (this machine only; stop with Ctrl+C)")
    if args.open:
        open_browser_when_ready(port)
    import uvicorn
    uvicorn.run(build_app(), host=HOST, port=port, log_level="info")
    return 0


def needs_utf8_restart() -> bool:
    """True where Python would read files and pipes in a legacy code page (Windows: cp1252, cp936, ...).

    The data files, the page and the Codex pipe are UTF-8, and much of the code opens files without naming
    an encoding. Python's UTF-8 mode fixes all of it at once, but it can only be chosen when Python starts.
    """
    import locale
    if sys.flags.utf8_mode or os.environ.get("WXCROP_UTF8_RESTARTED") == "1":
        return False
    return locale.getpreferredencoding(False).lower().replace("-", "").replace("_", "") != "utf8"


def restart_in_utf8_mode(argv: list[str]) -> int:
    env = dict(os.environ, PYTHONUTF8="1", WXCROP_UTF8_RESTARTED="1")
    try:
        return subprocess.call([sys.executable, str(Path(__file__).resolve()), *argv], env=env)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(restart_in_utf8_mode(sys.argv[1:]) if needs_utf8_restart() else main())
