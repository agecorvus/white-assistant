"""Talks to the brain: signed requests, reports, and waiting for tasks."""

from __future__ import annotations

import hashlib
import hmac
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from .actions import data_log
from .tasks import do_task


def sign(token: str, stamp: str, method: str, path: str, body: bytes) -> str:
    """HMAC-SHA256 of the request; same formula as brain/white/signature.py."""
    key = hashlib.sha256(token.encode()).hexdigest().encode()
    message = f"{stamp}\n{method.upper()} {path}\n".encode() + (body or b"")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def _request(cfg: dict, path: str, body: dict | None = None, wait: int = 15) -> dict:
    url = cfg.get("WHITE_URL", "http://192.168.1.10:8700").rstrip("/") + path
    data = json.dumps(body).encode() if body is not None else None
    method = "POST" if data is not None else "GET"
    stamp = str(int(time.time()))
    path_signed = urllib.parse.urlsplit(url).path
    request = urllib.request.Request(url, data=data, method=method, headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cfg['AGENT_TOKEN']}",
        "X-Stamp": stamp,
        "X-Signature": sign(cfg["AGENT_TOKEN"], stamp, method, path_signed, data or b""),
    })
    with urllib.request.urlopen(request, timeout=wait) as r:
        return json.loads(r.read())


def attend(cfg: dict, tasks: list) -> None:
    """Does each task and returns its result to the brain."""
    for t in tasks if isinstance(tasks, list) else []:
        if not isinstance(t, dict) or "id" not in t:
            continue
        try:
            ok, output = do_task(cfg, t)
        except Exception as exc:  # a broken task does not bring the agent down
            ok, output = False, f"Error in the agent: {exc}"
        try:
            _request(cfg, f"/api/agents/tasks/{int(t['id'])}/result", {"ok": ok, "output": output})
        except (urllib.error.URLError, OSError, ValueError) as exc:
            print(f"I couldn't return task {t['id']}: {exc}", file=sys.stderr)


def poll(cfg: dict, wait: int = 0) -> tuple[bool, bool]:
    """Asks for tasks and handles them (with "wait", the brain holds the request until there is one).
    Returns (False if the brain gives it no tasks (shared token), whether there were tasks)."""
    try:
        path = "/api/agents/tasks" + (f"?wait={int(wait)}" if wait else "")
        tasks = _request(cfg, path, wait=15 + int(wait)).get("tasks")
        attend(cfg, tasks)
        return True, bool(tasks)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return False, False
    except (urllib.error.URLError, OSError, ValueError):
        pass
    return True, False


def wait_for_tasks(cfg: dict, seconds: float, poll_every: float) -> None:
    """Listens for tasks during `seconds`: long poll (they arrive in <1 s); if the brain does not
    support it and answers at once, asks again every `poll_every` seconds."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        t0 = time.monotonic()
        follow, had = poll(cfg, int(min(20, max(0, end - t0 - 1))))
        if not follow:
            time.sleep(max(0.0, end - time.monotonic()))
            return
        if not had and time.monotonic() - t0 < 2:
            time.sleep(max(1.0, min(poll_every, end - time.monotonic())))


def send(cfg: dict, inf: dict) -> dict:
    """Sends the report and who the agent is. The answer carries its tasks, if any."""
    return _request(cfg, "/api/agents/report",
                     {"machine": cfg["MACHINE"], "report": inf, "log": data_log(cfg)})
