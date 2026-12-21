"""Log of executed actions (what, when, who asked for it).

It is written twice:
- in the database, to query it from the panel;
- in an append-only JSONL file, readable with `tail` even if the database
  fails.

Secrets are never logged: parameters whose name looks like a credential are
replaced by "***".
"""

from __future__ import annotations

import json
import threading
from contextvars import ContextVar
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import mask
from .db import BaseData

WORDS_SECRET = ("token", "key", "password", "password", "password", "secret", "key")


def hide_secrets(data: dict) -> dict:
    clean = {}
    for k, v in data.items():
        if any(p in k.lower() for p in WORDS_SECRET):
            clean[k] = "***"
        elif isinstance(v, dict):
            clean[k] = hide_secrets(v)
        else:
            clean[k] = v
    return clean


# Context of the command in progress: the core sets it and the AI calls fill it in, so every logged
# action knows what was asked, with which AI and how much it cost.
_command: ContextVar[str] = ContextVar("command_log", default="")
_ai: ContextVar[dict | None] = ContextVar("ai_log", default=None)

AIS = ("none", "claude", "gpt", "gemini")


def pin_down_command(text: str):
    """Starts a command. Returns the marks needed to close it."""
    # A password said out loud or in the chat never reaches the log.
    from .strongbox import seems_secret
    if seems_secret(text or ""):
        text = "[command with a password: not stored]"
    return _command.set(text or ""), _ai.set({"ai": "none", "cost": 0.0})


def drop_command(marks) -> None:
    _command.reset(marks[0])
    _ai.reset(marks[1])


def add_up_ai(provider: str, cost: float) -> None:
    """The orchestrator reports every paid AI call here."""
    usage = _ai.get()
    if usage is None:
        return
    usage["ai"] = provider if provider in AIS else usage["ai"]
    usage["cost"] = round(usage["cost"] + float(cost or 0), 6)


class LogActions:
    def __init__(self, db: BaseData, file: Path, zone_hourly: str = "Europe/Madrid"):
        self.db = db
        self.file = file
        self.zone = ZoneInfo(zone_hourly)
        file.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def note(
        self,
        action: str,
        who: str,
        channel: str,
        parameters: dict | None = None,
        result: str = "",
        ok: bool = True,
        *,
        command: str | None = None,
        status: str | None = None,
        reversible: bool = False,
        id_undo: int | str | None = None,
        ai: str | None = None,
        cost: float | None = None,
    ) -> int:
        """Writes an action to the database and the JSONL file. Returns the row id."""
        ts = datetime.now(self.zone).isoformat(timespec="seconds")
        result = mask.mask(result or "")
        params = json.dumps(mask.mask_data(hide_secrets(parameters or {})), ensure_ascii=False)
        if status is None:
            status = "simulated" if action.endswith("(trial)") else ("ok" if ok else "failure")
        usage = _ai.get() or {}
        ai = ai if ai is not None else usage.get("ai", "none")
        cost = float(cost if cost is not None else usage.get("cost", 0.0))
        command = mask.mask(command if command is not None else _command.get())[:500]
        id_d = str(id_undo) if id_undo else ""
        with self.db.cursor() as cur:
            cur.execute(
                "INSERT INTO actions (ts, who, channel, action, parameters, result, ok, "
                "command, status, reversible, id_undo, ai, cost) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ts, who, channel, action, params, result[:2000], int(ok),
                 command, status, int(bool(reversible and id_d)), id_d, ai, cost),
            )
            id_row = cur.lastrowid
        line = json.dumps(
            {
                "hour": ts, "who": who, "channel": channel, "command": command, "action": action,
                "parameters": json.loads(params), "result": status, "detail": result[:2000],
                "reversible": bool(reversible and id_d), "id_undo": id_d, "ai": ai, "cost": cost,
                "ts": ts, "ok": ok,  # compatibility with whatever already reads the file
            },
            ensure_ascii=False,
        )
        with self._lock, self.file.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        return id_row

    def purge(self, days: int) -> int:
        """Deletes anything older than `days` from the database and the JSONL. Returns how many rows."""
        if days <= 0:
            return 0
        limit = (datetime.now(self.zone) - timedelta(days=days)).isoformat(timespec="seconds")
        with self.db.cursor() as cur:
            cur.execute("DELETE FROM actions WHERE ts < ?", (limit,))
            deleted = cur.rowcount
        with self._lock:
            if self.file.exists():
                keep = []
                for line in self.file.read_text(encoding="utf-8").splitlines():
                    try:
                        ts = json.loads(line).get("hour") or json.loads(line).get("ts") or ""
                    except ValueError:
                        ts = ""
                    if not ts or ts >= limit:
                        keep.append(line)
                tmp = self.file.with_suffix(".tmp")
                tmp.write_text("".join(x + "\n" for x in keep), encoding="utf-8")
                tmp.replace(self.file)
        return deleted

    def search(self, n: int = 100, only_errors: bool = False, text: str = "",
               before_of: int | None = None) -> list[dict]:
        """For the log screen: filters by errors and by text; pages backwards by id."""
        conditions, values = [], []
        if only_errors:
            conditions.append("status = 'failure'")
        if text:
            conditions.append("(action LIKE ? OR result LIKE ? OR who LIKE ? OR parameters LIKE ?)")
            values += [f"%{text}%"] * 4
        if before_of:
            conditions.append("id < ?")
            values.append(before_of)
        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        with self.db.cursor() as cur:
            cur.execute(f"SELECT * FROM actions {where} ORDER BY id DESC LIMIT ?", (*values, n))
            rows = [dict(f) for f in cur.fetchall()]
        for f in rows:
            f["parameters"] = json.loads(f["parameters"])
            f["ok"] = bool(f["ok"])
            f["reversible"] = bool(f["reversible"])
        return rows

    def errors_since(self, ts: str) -> int:
        with self.db.cursor() as cur:
            return cur.execute("SELECT COUNT(*) FROM actions WHERE ok = 0 AND ts >= ?", (ts,)).fetchone()[0]

    def latest(self, n: int = 50) -> list[dict]:
        with self.db.cursor() as cur:
            cur.execute("SELECT * FROM actions ORDER BY id DESC LIMIT ?", (n,))
            rows = [dict(f) for f in cur.fetchall()]
        for f in rows:
            f["parameters"] = json.loads(f["parameters"])
            f["ok"] = bool(f["ok"])
            f["reversible"] = bool(f["reversible"])
        return rows
