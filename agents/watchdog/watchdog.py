#!/usr/bin/env python3
"""White's watchdog: warns when White itself stops responding and, if allowed, restarts it.

It lives OUTSIDE the brain (if White goes down, White can't tell you about it).
Meant for a cron job on the server every 5 minutes, as root:

    python3 /opt/white/agents/watchdog/watchdog.py --config watchdog.env

On each sweep:
1. It asks each service for `/health` (brain on 8700, query on 8701, and any other you add) and
   looks at the state of its container with `docker inspect`.
2. It saves the state in `watchdog.json` (White's data folder): the brain reads it and turns it
   into alerts ("the query panel is not responding", "the brain was down from 03:10 to 03:25").
3. Every change (down / recovered / restarted) is also noted in the vault, in
   `80-White/Watchdog.md`: you can see it in Obsidian even if White is down.
4. Only with `RESTART=yes`: after `FAILURES_RESTART` failures in a row it restarts that container
   with `docker restart` (it never creates it, stops it or touches images), at most
   `MAX_RESTARTS_HOUR` times per hour in total. By default `RESTART=no`: it only warns.

The brain already watches the agents of the machines ("no news from the agent" after 10 minutes
of silence), so that is not repeated here.

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

VERSION = 1

# service = (health url, container)
SERVICES_DEFAULT = {
    "brain": ("http://192.168.1.10:8700/health", "white-brain"),
    "query": ("http://192.168.1.10:8701/health", "white-query"),
}
NAMES = {"brain": "White's brain", "query": "the query panel", "voice": "the voice"}


def read_config(path: str | None) -> dict:
    """KEY=value file (like .env). Environment variables win."""
    values: dict[str, str] = {}
    if path and Path(path).is_file():
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                values[k.strip()] = v.strip()
    values.update({k: v for k, v in os.environ.items() if k.startswith("WATCHDOG_") or k in (
        "SERVICES", "STATUS", "NOTE_VAULT", "RESTART", "FAILURES_RESTART", "MAX_RESTARTS_HOUR")})
    services = dict(SERVICES_DEFAULT)
    # SERVICES=name|url|container,name|url|container (replaces the default ones)
    if values.get("SERVICES"):
        services = {}
        for chunk in values["SERVICES"].split(","):
            portions = [p.strip() for p in chunk.split("|")]
            if len(portions) >= 2 and portions[0]:
                services[portions[0]] = (portions[1], portions[2] if len(portions) > 2 else "")
    return {
        "services": services,
        "status": values.get("STATUS", "/srv/white/data/watchdog.json"),
        "note": values.get("NOTE_VAULT", "/srv/vault/80-White/Watchdog.md"),
        "restart": values.get("RESTART", "no").lower() in ("yes", "1", "true"),
        "failures_restart": int(values.get("FAILURES_RESTART", "3") or 3),
        "max_restarts_hour": int(values.get("MAX_RESTARTS_HOUR", "2") or 2),
    }


# ---------- checks (replaced in the tests) ----------

def ask_health(url: str, timeout: float = 5.0) -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 - LAN URL, from the config
            if r.status != 200:
                return False, f"HTTP {r.status}"
            data = json.loads(r.read(2000) or b"{}")
            return (True, "") if data.get("ok") else (False, 'it answers without "ok"')
    except Exception as exc:  # noqa: BLE001 - any failure means "not responding"
        return False, f"{type(exc).__name__}: {exc}"[:200]


def status_container(name: str) -> str:
    """running / exited / restarting / unhealthy... or "unknown"."""
    if not name:
        return ""
    try:
        r = subprocess.run(["docker", "inspect", "-f", "{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}",
                            name], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    if r.returncode != 0:
        return "does not exist"
    status, _, health = r.stdout.strip().partition(" ")
    return "unhealthy" if health.strip() == "unhealthy" else status


def restart_container(name: str) -> tuple[bool, str]:
    try:
        r = subprocess.run(["docker", "restart", "-t", "20", name], capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return r.returncode == 0, (r.stderr or r.stdout).strip()[:200]


# ---------- one sweep ----------

def _hour(iso: str) -> str:
    return iso[11:16] if iso else "?"


def sweep(cfg: dict, status: dict, now: datetime, health=ask_health, container=status_container,
           restart=restart_container) -> tuple[dict, list[str]]:
    """Checks everything and returns (new state, lines for the vault)."""
    now_iso = now.isoformat(timespec="seconds")
    earlier = status.get("services", {})
    hour_back = (now - timedelta(hours=1)).isoformat(timespec="seconds")
    restarts = [r for r in status.get("restarts", []) if r.get("ts", "") >= hour_back]
    outages = [c for c in status.get("outages", [])
              if c.get("until", "") >= (now - timedelta(days=7)).isoformat(timespec="seconds")]
    lines: list[str] = []
    services = {}
    for name, (url, cont) in cfg["services"].items():
        ok, error = health(url)
        est_cont = container(cont)
        if est_cont == "exited" and not ok:
            error = error or "container stopped"
        p = earlier.get(name, {})
        s = {"ok": ok, "url": url, "container": cont, "status_container": est_cont,
             "failures": 0 if ok else p.get("failures", 0) + 1, "error": "" if ok else error,
             "since": p.get("since", now_iso) if p.get("ok", True) == ok else now_iso}
        legible = NAMES.get(name, name)
        if not ok and p.get("ok", True):
            lines.append(f"- {now_iso[:16].replace('T', ' ')} ❌ {legible} is not responding: {error}")
        if ok and p and not p.get("ok", True):
            outages.append({"service": name, "since": p.get("since", ""), "until": now_iso})
            lines.append(f"- {now_iso[:16].replace('T', ' ')} ✅ {legible} is responding again "
                          f"(down since {_hour(p.get('since', ''))})")
        # Safe restart: only if it is allowed, the container exists and it was not stopped by hand
        # (exited = somebody stopped it: it is not started on its own).
        if (not ok and cfg["restart"] and cont and est_cont not in ("exited", "does not exist", "unknown", "")
                and s["failures"] >= cfg["failures_restart"] and len(restarts) < cfg["max_restarts_hour"]):
            done, output = restart(cont)
            restarts.append({"ts": now_iso, "service": name, "ok": done, "output": output})
            s["failures"] = 0
            lines.append(f"- {now_iso[:16].replace('T', ' ')} 🔄 restarted {cont}: "
                          f"{'ok' if done else 'failed: ' + output}")
        services[name] = s
    new = {"version": VERSION, "checked": now_iso, "restart": cfg["restart"],
             "services": services, "restarts": restarts, "outages": outages[-50:]}
    return new, lines


def save_json(path: str, data: dict) -> None:
    """Atomic write: the brain never reads a half-written JSON."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".watchdog-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, target)


def note_vault(path: str, lines: list[str]) -> None:
    """Appends to the end of the note (never deletes). If the folder does not exist, it does nothing."""
    if not lines or not path or not Path(path).parent.is_dir():
        return
    note = Path(path)
    fresh = not note.exists()
    with note.open("a", encoding="utf-8") as f:
        if fresh:
            f.write("# White's watchdog\n\nChanges in White's state seen from outside "
                    "(agents/watchdog). The watchdog writes this; there is no need to edit it.\n\n")
        f.write("\n".join(lines) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="White's watchdog")
    ap.add_argument("--config", help="KEY=value file")
    ap.add_argument("--show", action="store_true", help="check and show the result without saving anything")
    args = ap.parse_args(argv)
    cfg = read_config(args.config)
    try:
        previous = json.loads(Path(cfg["status"]).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = {}
    now = datetime.now().astimezone()
    new, lines = sweep(cfg, previous, now,
                           restart=(lambda c: (False, "--show mode")) if args.show else restart_container)
    if args.show:
        print(json.dumps(new, ensure_ascii=False, indent=1))
        print("\n".join(lines))
        return 0
    save_json(cfg["status"], new)
    note_vault(cfg["note"], lines)
    return 0 if all(s["ok"] for s in new["services"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
