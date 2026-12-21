"""Alerts from White's watchdog.

The watchdog (`agents/watchdog/watchdog.py`) runs outside the brain, in the
server's cron, and leaves its state in `<data>/watchdog.json`. Here it is read and
turned into alerts:

- a service that is not answering now (e.g. the read-only panel) -> urgent;
- an outage that ended within the last 24 h -> informative ("was down from...");
- an automatic restart within the last hour -> important;
- the watchdog has not checked for over 15 min -> important (has its cron task
  stopped?).

Without the file (watchdog not installed) there are no alerts.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

MINUTES_OLD = 15
MACHINE = "white · watchdog"
NAMES = {"brain": "White's brain", "query": "The read-only panel", "voice": "The voice"}


def read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def alerts(path: Path, now: datetime) -> list[dict]:
    d = read(path)
    if not isinstance(d, dict) or not d.get("checked"):
        return []
    res = []

    def add(priority, message):
        res.append({"machine": MACHINE, "level": {"urgent": "error", "important": "alert"}.get(priority, "info"),
                    "priority": priority, "message": message})

    try:
        checked = datetime.fromisoformat(d["checked"])
    except ValueError:
        return []
    if now - checked > timedelta(minutes=MINUTES_OLD):
        add("important", f"The watchdog has not checked since {d['checked'][11:16]}: "
                             "has its cron task stopped?")
    for name, s in sorted((d.get("services") or {}).items()):
        if isinstance(s, dict) and not s.get("ok", True):
            add("urgent", f"{NAMES.get(name, name)} has not answered since {str(s.get('since', ''))[11:16]}"
                              f" ({s.get('error') or s.get('status_container') or 'no details'})")
    since = (now - timedelta(hours=24)).isoformat(timespec="seconds")
    for c in d.get("outages") or []:
        if isinstance(c, dict) and c.get("until", "") >= since:
            add("info", f"{NAMES.get(c.get('service'), c.get('service'))} was down from "
                                  f"{str(c.get('since', ''))[11:16]} to {str(c.get('until', ''))[11:16]}")
    hour = (now - timedelta(hours=1)).isoformat(timespec="seconds")
    for r in d.get("restarts") or []:
        if isinstance(r, dict) and r.get("ts", "") >= hour:
            add("important", f"The watchdog restarted {r.get('service')} at {str(r.get('ts'))[11:16]} "
                                 f"({'ok' if r.get('ok') else 'failed'})")
    return res
