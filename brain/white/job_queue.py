"""Queue of jobs with steps.

A "job" is a list of steps (tool + parameters) that White does one by one.
Everything is kept in the `jobs` table:

- each finished step is saved at once (if the brain restarts, it is not lost);
- before each step it checks whether the user said "cancel", whether the time
  limit has passed and whether the spending limit has passed;
- if something cuts it short, the job is marked "interrupted" with the reason and
  an urgent alert appears (which Telegram sends); "resume job N" continues from
  the first step not done, without repeating what was done;
- at start-up, jobs that were "in_progress" become "interrupted" (reason
  "restart"): they never resume on their own.

Everything starts in SIMULATION: the default runner does nothing real, it only
notes "simulated". A real runner is injected with `execute(id, runner=...)` and
must respect the confirmations of `core.py`.

Statuses: pending, in_progress, finished, cancelled, interrupted.
"""

from __future__ import annotations

import json
from datetime import datetime
from zoneinfo import ZoneInfo

from .db import BaseData

MAX_STEPS = 30                 # cap on steps per job
LIMIT_SEG = 600               # default maximum time (10 min)
LIMIT_SPENDING = 1.0             # default maximum spending (in the currency of the spending control)
MACHINE_ALERT = "white · jobs"
ACTIVE = ("pending", "in_course")


def runner_simulated(tool: str, params: dict) -> tuple[bool, str, float]:
    """Does nothing real: returns (ok, text, cost)."""
    return True, f"simulated: {tool}", 0.0


class QueueJobs:
    def __init__(self, db: BaseData, zone: str, clock=None):
        self.db = db
        self.zone = ZoneInfo(zone)
        self.clock = clock or (lambda: datetime.now(self.zone))

    def _now(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    # ---- reading -------------------------------------------------------

    def one(self, id_: int) -> dict | None:
        with self.db.cursor() as cur:
            f = cur.execute("SELECT * FROM jobs WHERE id=?", (id_,)).fetchone()
        if not f:
            return None
        return {**dict(f), "steps": json.loads(f["steps"])}

    def list_all(self, n: int = 10) -> list[dict]:
        with self.db.cursor() as cur:
            rows = cur.execute("SELECT id FROM jobs ORDER BY id DESC LIMIT ?", (n,)).fetchall()
        return [self.one(f["id"]) for f in rows]

    def text_status(self) -> str:
        listing = self.list_all(5)
        if not listing:
            return "There are no jobs in the queue."
        lines = []
        for t in listing:
            facts = sum(1 for p in t["steps"] if p.get("done"))
            extra = f" ({t['reason']})" if t["reason"] else ""
            lines.append(f"#{t['id']} {t['text'][:60]}: {t['status']}, "
                          f"{facts}/{len(t['steps'])} steps{extra}")
        return "Jobs:\n" + "\n".join(lines)

    # ---- writing -------------------------------------------------------

    def enqueue(self, text: str, steps: list[dict], who: str, channel: str,
                limit_seg: int = LIMIT_SEG, limit_spending: float = LIMIT_SPENDING,
                simulation: bool = True) -> int:
        """Saves a new job. Each step: {"tool": str, "params": dict}."""
        clean_ones = [{"tool": str(p["tool"]), "params": dict(p.get("params") or {}),
                    "done": False, "result": ""} for p in steps[:MAX_STEPS]]
        if not clean_ones:
            raise ValueError("A job needs at least one step.")
        now = self._now()
        with self.db.cursor() as cur:
            cur.execute(
                "INSERT INTO jobs (ts, updated, text, who, channel, steps, status,"
                " limit_seg, limit_spending, simulation) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (now, now, text[:300], who, channel, json.dumps(clean_ones, ensure_ascii=False),
                 "pending", int(limit_seg), float(limit_spending), 1 if simulation else 0))
            return cur.lastrowid

    def _save(self, id_: int, **fields) -> None:
        if "steps" in fields:
            fields["steps"] = json.dumps(fields["steps"], ensure_ascii=False)
        if "reason" in fields:
            fields["reason"] = fields["reason"][:300]
        fields["updated"] = self._now()
        sets = ", ".join(f"{k}=?" for k in fields)
        with self.db.cursor() as cur:
            cur.execute(f"UPDATE jobs SET {sets} WHERE id=?", (*fields.values(), id_))

    def cancel(self, id_: int | None = None) -> tuple[bool, str]:
        """Cancels the given job, or the last active one. The one in progress notices
        before its next step."""
        if id_ is None:
            with self.db.cursor() as cur:
                f = cur.execute("SELECT id FROM jobs WHERE status IN ('pending','in_course')"
                                " ORDER BY id DESC LIMIT 1").fetchone()
            if not f:
                return False, "There is no active job to cancel."
            id_ = f["id"]
        t = self.one(id_)
        if not t:
            return False, f"Job {id_} does not exist."
        if t["status"] not in ACTIVE + ("interrupted",):
            return False, f"Job {id_} was already {t['status']}."
        self._save(id_, status="cancelled", reason="cancelled by the user")
        return True, f"Job {id_} cancelled."

    def resume(self, id_: int) -> tuple[bool, str]:
        t = self.one(id_)
        if not t:
            return False, f"Job {id_} does not exist."
        if t["status"] != "interrupted":
            return False, f"Job {id_} is {t['status']}; only interrupted ones can be resumed."
        self._save(id_, status="pending", reason="")
        return True, f"Job {id_} ready to resume."

    def recover_to_start_up(self) -> int:
        """Whatever was in progress at shutdown becomes interrupted (it does not resume on its own)."""
        with self.db.cursor() as cur:
            cur.execute("UPDATE jobs SET status='interrupted', reason='restart', updated=?"
                        " WHERE status='in_course'", (self._now(),))
            return cur.rowcount

    # ---- running -------------------------------------------------------

    def run(self, id_: int, runner=None) -> dict:
        """Does the pending steps one by one and returns the final job."""
        runner = runner or runner_simulated
        t = self.one(id_)
        if not t or t["status"] != "pending":
            return t or {}
        self._save(id_, status="in_course")
        start = self.clock()
        spending = t["spending"]
        steps = t["steps"]
        for i, p in enumerate(steps):
            if p.get("done"):
                continue
            current = self.one(id_)
            if current["status"] == "cancelled":
                return current
            if (self.clock() - start).total_seconds() > t["limit_seg"]:
                self._save(id_, status="interrupted", reason="time limit exceeded")
                return self.one(id_)
            if spending > t["limit_spending"]:
                self._save(id_, status="interrupted", reason="spending limit exceeded")
                return self.one(id_)
            try:
                ok, text, cost = runner(p["tool"], p["params"])
            except Exception as e:  # a runner failure does not take down the brain
                ok, text, cost = False, f"error: {e}", 0.0
            spending += cost
            p["result"] = text[:200]
            if not ok:
                self._save(id_, steps=steps, step_current=i, spending=spending,
                              status="interrupted", reason=f"step {i + 1} failed: {text[:120]}")
                return self.one(id_)
            p["done"] = True
            self._save(id_, steps=steps, step_current=i + 1, spending=spending)
        # If someone cancelled during the last step, that is respected.
        if self.one(id_)["status"] != "cancelled":
            self._save(id_, status="finished")
        return self.one(id_)

    # ---- alerts --------------------------------------------------------

    def alerts(self) -> list[dict]:
        """Urgent alerts (sent by Telegram) for interrupted jobs."""
        with self.db.cursor() as cur:
            rows = cur.execute("SELECT id FROM jobs WHERE status='interrupted'"
                                " ORDER BY id DESC LIMIT 5").fetchall()
        output = []
        for f in rows:
            t = self.one(f["id"])
            output.append({"machine": MACHINE_ALERT, "level": "alert", "priority": "urgent",
                           "message": f"Job {t['id']} interrupted: {t['reason'] or 'no reason given'}. "
                                      f"Say \"resume job {t['id']}\" or \"cancel the job\"."})
        return output
