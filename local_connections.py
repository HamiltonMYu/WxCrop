"""Single-user local install only: save or remove the key of an optional service from the page.

``local_app.py`` adds these two routes; ``api.py`` (the shared server) never does, so on a server keys stay in ``.env``
and no visitor can change them.

    POST   /api/local/connections/{id}   {"values": {"CARTO_API": "..."}, "force": false}
    DELETE /api/local/connections/{id}

A saved key is checked against the service where ``connections.VERIFIERS`` has a check, written to ``.env`` (created
with owner-only permissions) and put into the running process, so the feature switches on without a restart. The key
is never returned, logged or placed in a URL.

A page of another website open in the same browser can send requests to 127.0.0.1. Both routes therefore accept a
request only when its Host is this machine and its Origin, if the browser sent one, is this same page.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Dict, Optional
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

import connections

_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
_ENV_LOCK = threading.Lock()


class SaveRequest(BaseModel):
    values: Dict[str, str] = Field(default_factory=dict)
    force: bool = False   # save a key the check did not accept (for example a key locked to a website)


def _hostname(netloc: str) -> str:
    return (urlsplit("//" + netloc).hostname or "").lower()


def require_same_machine(request: Request) -> None:
    host = request.headers.get("host", "")
    if _hostname(host) not in _LOCAL_HOSTS:
        raise HTTPException(status_code=403, detail="Keys can only be changed from this machine.")
    origin = request.headers.get("origin")
    if origin is not None:
        parts = urlsplit(origin)
        if parts.scheme != "http" or parts.netloc.lower() != host.lower():
            raise HTTPException(status_code=403, detail="Keys can only be changed from the WxCrop page itself.")


def update_env_file(path: Path, changes: Dict[str, Optional[str]]) -> None:
    """Set (value) or remove (None) variables in a .env file. Every other line is kept as it is."""
    with _ENV_LOCK:
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        kept, done = [], set()
        for line in lines:
            name = line.split("=", 1)[0].strip().removeprefix("export ").strip() if "=" in line and not line.lstrip().startswith("#") else None
            if name in changes:
                if changes[name] is not None and name not in done:
                    kept.append(f"{name}={changes[name]}")
                done.add(name)
            else:
                kept.append(line)
        for name, value in changes.items():
            if value is not None and name not in done:
                kept.append(f"{name}={value}")
        tmp = path.with_name(path.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(kept) + ("\n" if kept else ""))
        if path.exists() and os.name != "nt":
            os.chmod(tmp, path.stat().st_mode & 0o777)
        os.replace(tmp, path)


def register(app, env_path: Path) -> None:
    """Add the two routes to the local app. Call before the shared API is mounted under /api."""

    def _definition(connection_id: str) -> dict:
        conn = connections.definition(connection_id)
        if conn is None:
            raise HTTPException(status_code=404, detail="No such connection.")
        if not conn["fields"]:
            raise HTTPException(status_code=400, detail="This connection has no key to save. Follow its steps, then press Check again.")
        return conn

    def save(connection_id: str, req: SaveRequest, request: Request) -> dict:
        require_same_machine(request)
        conn = _definition(connection_id)
        names = [f["env"] for f in conn["fields"]]
        values = {name: (req.values.get(name) or "").strip() for name in names}
        for name, value in values.items():
            if not connections.VALUE_RE.match(value):
                raise HTTPException(status_code=400, detail=f"{name} does not look like a key: paste it as one piece, without spaces or quotes.")
        check, message = connections.VERIFIERS.get(connection_id, lambda _v: ("unchecked", "Saved."))(values)
        if check == "rejected" and not req.force:
            raise HTTPException(status_code=400, detail={"message": message, "rejected": True})
        update_env_file(env_path, dict(values))
        os.environ.update(values)
        return {"saved": True, "id": connection_id, "check": check, "message": message, "report": connections.report()}

    def remove(connection_id: str, request: Request) -> dict:
        require_same_machine(request)
        conn = _definition(connection_id)
        names = [f["env"] for f in conn["fields"]]
        update_env_file(env_path, {name: None for name in names})
        for name in names:
            os.environ.pop(name, None)
        return {"removed": True, "id": connection_id, "report": connections.report()}

    app.add_api_route("/api/local/connections/{connection_id}", save, methods=["POST"])
    app.add_api_route("/api/local/connections/{connection_id}", remove, methods=["DELETE"])
