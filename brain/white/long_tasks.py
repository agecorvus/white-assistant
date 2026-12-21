"""Long task control.

If a multi-step task is interrupted halfway (the connection drops or a limit is
reached), White notes which step it was on and what is left, and resumes without
repeating what was done.

A "long task" is a command that goes through Claude and uses tools. The
orchestrator notes every finished step here (tool, parameters and short result).
If the command ends well, the task is marked as finished. If it is cut short
(API failure, spending limit, too many rounds), it is marked as interrupted with
the reason, and:

- an informative "Unfinished task" alert appears;
- "what was left unfinished?" explains it without using AI;
- "resume" (or "carry on with that") goes back to Claude with the original
  command and the list of finished steps, asking it not to repeat them;
- "forget the previous task" drops it.

Tasks for the agents already persist on their own (`agent_tasks` table): if the
connection drops, the agent collects them anyway.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .db import BaseData

import re

# "resume", "carry on with that"... (text already normalised: no accents or punctuation).
PATTERN_RESUME = re.compile(
    r"^(white )?(resume|resume it|resume the task|resume that|carry on with (that|it|the previous task)|"
    r"continue the task|continue what you were doing|finish what you started|pick up where you left off)( please)?$")

HOURS_RESUME = 24     # an older interrupted task is no longer offered
MAX_STEPS = 40          # cap on the steps noted per task
MACHINE_ALERT = "white · tasks"


class TasksLong:
    def __init__(self, db: BaseData, zone: str, clock=None):
        self.db = db
        self.zone = ZoneInfo(zone)
        self.clock = clock or (lambda: datetime.now(self.zone))

    def _now(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    def kick_off(self, text: str, who: str, channel: str) -> int:
        now = self._now()
        with self.db.cursor() as cur:
            cur.execute("INSERT INTO long_tasks (ts, updated, text, who, channel, steps, status, reason) "
                        "VALUES (?, ?, ?, ?, ?, '[]', 'in_course', '')", (now, now, text[:2000], who, channel))
            return cur.lastrowid

    def one(self, id_: int) -> dict | None:
        with self.db.cursor() as cur:
            f = cur.execute("SELECT * FROM long_tasks WHERE id = ?", (id_,)).fetchone()
        return {**dict(f), "steps": json.loads(f["steps"])} if f else None

    def step(self, id_: int, tool: str, params: dict, result: str, ok: bool,
             pending: int | None = None) -> None:
        t = self.one(id_)
        if not t or len(t["steps"]) >= MAX_STEPS:
            return
        t["steps"].append({"tool": tool, "params": params, "result": result[:300],
                           "ok": ok, "pending": pending})
        with self.db.cursor() as cur:
            cur.execute("UPDATE long_tasks SET steps = ?, updated = ?, status = 'in_course' WHERE id = ?",
                        (json.dumps(t["steps"], ensure_ascii=False), self._now(), id_))

    def close(self, id_: int, status: str, reason: str = "") -> None:
        with self.db.cursor() as cur:
            cur.execute("UPDATE long_tasks SET status = ?, reason = ?, updated = ? WHERE id = ?",
                        (status, reason[:300], self._now(), id_))

    def interrupted(self) -> dict | None:
        """The last unfinished task from the past 24 h (with at least one step done)."""
        since = (self.clock() - timedelta(hours=HOURS_RESUME)).isoformat(timespec="seconds")
        with self.db.cursor() as cur:
            f = cur.execute("SELECT id FROM long_tasks WHERE status = 'interrupted' AND updated >= ? "
                            "ORDER BY id DESC LIMIT 1", (since,)).fetchone()
        return self.one(f["id"]) if f else None

    def abandon(self) -> dict | None:
        t = self.interrupted()
        if t:
            self.close(t["id"], "abandoned", t["reason"])
        return t

    def alerts(self) -> list[dict]:
        t = self.interrupted()
        if not t:
            return []
        return [{"machine": MACHINE_ALERT, "level": "info", "priority": "info",
                 "message": f"Unfinished task: \"{t['text'][:80]}\" ({len(t['steps'])} steps done). "
                            'Say "resume" to continue or "forget the previous task".'}]


def describe_step(p: dict) -> str:
    params = ", ".join(f"{k}={v}" for k, v in (p.get("params") or {}).items())
    status = 'waiting for your "yes"' if p.get("pending") else ("okay" if p.get("ok") else "failed")
    return f"{p['tool']}({params}) → {status}: {p.get('result', '')}"


def text_status(t: dict) -> str:
    """What the user is told, without AI."""
    lines = [f"\"{t['text']}\" was left unfinished ({t['reason'] or 'no reason given'})."]
    if t["steps"]:
        lines.append("Done so far:")
        lines += [f"{i}. {describe_step(p)}" for i, p in enumerate(t["steps"], 1)]
    lines.append('Say "resume" to continue without repeating anything, or "forget the previous task".')
    return "\n".join(lines)


def prompt_resume(t: dict) -> str:
    """What Claude receives when resuming: the command and what was done, so it is not repeated."""
    steps = "\n".join(f"{i}. {describe_step(p)}" for i, p in enumerate(t["steps"], 1)) or "(none)"
    return (f"Resume this command, which was interrupted ({t['reason'] or 'no reason given'}): \"{t['text']}\".\n"
            f"Steps already done (do NOT repeat them; use their results):\n{steps}\n"
            "Do only what is missing and tell me at the end what you completed.")
