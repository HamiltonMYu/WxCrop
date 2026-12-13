"""Optional plug-in: the outside accounts WxCrop can use, whether each is connected, and what each one switches on.

Every map layer, loss estimate and crop table reads public data and needs no account. Two things do need one:

  chat_model   the Ask AI chat      a ChatGPT subscription through the Codex CLI (local_app.py) or OPENAI_API_KEY
  carto        the Light basemap    a free CARTO basemap key (CARTO_API)

``GET /v1/connections`` reports, for each, whether it is connected, what it switches on and how to get it. The page
(``web/connections.js``) uses the answer to switch the feature off or on and to show the steps. No key or token is ever
returned: only whether one is set. Keys are written by ``local_connections.py``, which exists on a single-user local
install only; on a shared server they stay in ``.env`` and the page offers no way to change them.

To add a service: one more entry in ``CONNECTIONS`` with its ``fields`` (environment variables) and, if the key can be
checked, a function in ``VERIFIERS``. To remove the feature: delete this file, ``local_connections.py``,
``web/connections.js``, ``test_cases/test_connections.py`` and the include block in ``api.py``.
"""

from __future__ import annotations

import os
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from fastapi import APIRouter

router = APIRouter(prefix="/v1/connections", tags=["connections"])

CARTO_TILE = "https://a.basemaps.cartocdn.com/rastertiles/light_all/6/17/27.png"   # one tile over Florida
VALUE_RE = re.compile(r"^[A-Za-z0-9._~+/=:@-]{8,400}$")                             # one token: no spaces, quotes or '#'

CONNECTIONS: Tuple[Dict[str, Any], ...] = (
    {
        "id": "chat_model",
        "title": "Chat model",
        "feature": "chat",
        "unlocks": "The Ask AI chat",
        "cost": "Your ChatGPT subscription, or a pay-per-use API key",
        "free": False,
        "fields": [],
    },
    {
        "id": "carto",
        "title": "CARTO basemap key",
        "feature": "light_basemap",
        "unlocks": "The Light basemap (the map works without it on OpenStreetMap or Satellite)",
        "cost": "Free (5 million tiles a month for research and other non-commercial use)",
        "free": True,
        "url": "https://carto.com/basemaps/apikey/",
        "steps": [
            "Open carto.com/basemaps/apikey and enter an e-mail address. No account or card is needed.",
            "The key arrives by e-mail within a minute.",
            "Paste it below and press Save. The Light basemap switches on at once.",
        ],
        "fields": [{"env": "CARTO_API", "label": "CARTO API key"}],
    },
)

NO_ACCOUNT_NEEDED = (
    "All weather and hazard layers (wind, rain, minimum temperature, night cloud, water deficit, heat, the three hazard indices), "
    "for past dates and the seven-day forecast",
    "County and crop loss estimates for hurricanes, freezes and dry heat",
    "The crop map, crop calendar and crop values",
    "The OpenStreetMap and Satellite basemaps",
)


def definition(connection_id: str) -> Optional[Dict[str, Any]]:
    return next((c for c in CONNECTIONS if c["id"] == connection_id), None)


# ── Chat model ────────────────────────────────────────────────────────────────────────────────────────────────────────

_CODEX_LOCK = threading.Lock()
_CODEX_CACHE: Dict[str, Any] = {"at": 0.0, "value": None}
CODEX_CACHE_SECONDS = 30


def _codex_login(fresh: bool) -> Tuple[bool, str]:
    """`codex login status` of this machine, remembered for a short time because it starts a process."""
    with _CODEX_LOCK:
        if not fresh and _CODEX_CACHE["value"] is not None and time.monotonic() - _CODEX_CACHE["at"] < CODEX_CACHE_SECONDS:
            return _CODEX_CACHE["value"]
        try:
            import local_app
            value = local_app.codex_login_status()
        except ImportError:
            value = (False, "The Codex backend is selected but local_app.py is missing.")
        _CODEX_CACHE.update(at=time.monotonic(), value=value)
        return value


def chat_state(fresh: bool = False) -> Dict[str, Any]:
    """Whether the chat has a model to talk to, and the steps to connect one for the backend this process uses."""
    if os.getenv("CROP_CHAT_LLM_BACKEND", "openai_api").strip().lower() in {"codex", "codex_cli"}:
        ready, message = _codex_login(fresh)
        return {
            "connected": ready,
            "method": "ChatGPT subscription through the Codex CLI",
            "detail": "Signed in with ChatGPT." if ready else message,
            "steps": [
                "Install the Codex CLI. Windows (PowerShell):  powershell -ExecutionPolicy ByPass -c \"irm https://chatgpt.com/codex/install.ps1 | iex\"   macOS or Linux:  curl -fsSL https://chatgpt.com/codex/install.sh | sh",
                "In a terminal run  codex login  and sign in with your ChatGPT account.",
                "Come back here and press Check again. No restart is needed.",
            ],
            "url": "https://developers.openai.com/codex/cli/",
            "alternative": "To pay per use instead, put OPENAI_API_KEY in the .env file and start with:  python local_app.py --backend api",
        }
    ready = bool(os.getenv("OPENAI_API_KEY", "").strip())
    return {
        "connected": ready,
        "method": "OpenAI API key (pay per use)",
        "detail": "OPENAI_API_KEY is set." if ready else "OPENAI_API_KEY is not set.",
        "steps": [
            "Create a key at platform.openai.com/api-keys. Use of the key is billed by OpenAI.",
            "Put it in the .env file of this install as OPENAI_API_KEY=... and restart.",
        ],
        "url": "https://platform.openai.com/api-keys",
        "alternative": "On your own machine the chat can use a ChatGPT subscription instead:  python local_app.py",
    }


def chat_ready() -> Tuple[bool, str]:
    """For the chat endpoint: (ready, what to tell the user). A 'not ready' answer is always checked fresh."""
    state = chat_state()
    if not state["connected"]:
        state = chat_state(fresh=True)
    if state["connected"]:
        return True, ""
    steps = " ".join(f"({i}) {s}" for i, s in enumerate(state["steps"], 1))
    return False, f"The chat is switched off because no model is connected ({state['detail']}). To switch it on: {steps} The maps and loss layers work without it."


# ── Key checks ────────────────────────────────────────────────────────────────────────────────────────────────────────

def verify_carto(values: Dict[str, str]) -> Tuple[str, str]:
    """('ok' | 'rejected' | 'unchecked', message). CARTO answers a missing or wrong key with a notice tile, so a key is
    good when its tile differs from the tile served without a key."""
    key = values.get("CARTO_API", "")
    try:
        import requests
        without = requests.get(CARTO_TILE, timeout=15)
        with_key = requests.get(CARTO_TILE, params={"key": key}, timeout=15)
    except Exception as error:   # no network, proxy, DNS: the key may still be good
        return "unchecked", f"Saved without a check: CARTO could not be reached ({type(error).__name__})."
    if with_key.status_code != 200:
        return "rejected", f"CARTO did not accept this key (HTTP {with_key.status_code})."
    if without.status_code == 200 and without.content == with_key.content:
        return "rejected", "CARTO did not accept this key: it returned the same notice tile as with no key. Check for a missing character."
    return "ok", "CARTO accepted the key."


VERIFIERS: Dict[str, Callable[[Dict[str, str]], Tuple[str, str]]] = {"carto": verify_carto}


# ── Report ────────────────────────────────────────────────────────────────────────────────────────────────────────────

def _fields_state(conn: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [{"env": f["env"], "label": f["label"], "set": bool(os.getenv(f["env"], "").strip())} for f in conn["fields"]]


def report(fresh: bool = False) -> Dict[str, Any]:
    out: List[Dict[str, Any]] = []
    features: Dict[str, bool] = {}
    for conn in CONNECTIONS:
        item = {k: conn[k] for k in ("id", "title", "feature", "unlocks", "cost", "free")}
        if conn["id"] == "chat_model":
            item.update(chat_state(fresh))
            item["fields"] = []
        else:
            fields = _fields_state(conn)
            item.update(connected=bool(fields) and all(f["set"] for f in fields), fields=fields,
                        steps=list(conn.get("steps", [])), url=conn.get("url"))
            item["detail"] = "Key is set." if item["connected"] else "No key yet."
        features[conn["feature"]] = bool(item["connected"])
        out.append(item)
    return {"connections": out, "features": features, "no_account_needed": list(NO_ACCOUNT_NEEDED)}


@router.get("")
def connections(fresh: bool = False) -> Dict[str, Any]:
    """What is connected and what each connection switches on. Never contains a key."""
    return report(fresh)
