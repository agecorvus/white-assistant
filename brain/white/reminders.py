"""Reminders by time and by context.

Three kinds, all from a normal sentence and without AI:

- **Time:** "remind me to call Peter tomorrow at 9", "... in 20 minutes", "... at 6
  in the afternoon". If the time has already passed today, it is tomorrow.
- **Context:** "remind me to buy resistors when I open the Arduino project". It keeps
  the words that matter ("arduino", "project") and fires when all of them appear
  together in one of your messages or in what White does: opening a project (its
  parts count too: "arduino_uno"), a guide, the workshop tab...
- **Machine:** "remind me to copy the photos when I turn on the PC". It fires when
  that machine of `MACHINES` goes from off to on.

When one fires, the text is added to the answer of that moment and it also appears as
an **urgent** alert (a pop-up in the panel, once) for 12 h or until you remove it.
There is no separate thread: the timed ones are checked every time someone asks for
the alerts (the panel does it every 30 s).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .db import BaseData
from .reminder_text import ErrorReminder, fits, interpret, normalize, words_key  # noqa: F401 (re-exported)

HOURS_VISIBLE = 12       # after firing, it stays in the alerts this long


class Reminders:
    def __init__(self, db: BaseData, zone: str, machines: dict | None = None, clock=None):
        self.db = db
        self.zone = ZoneInfo(zone)
        self.machines = machines or {}
        self.clock = clock or (lambda: datetime.now(self.zone))
        self._powered: dict[str, bool] = {}   # last state seen of each machine

    def _now(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    @staticmethod
    def _row(f) -> dict:
        return {"id": f["id"], "text": f["text"], "kind": f["kind"], "at": f["at"],
                "context": f["context"], "words": f["words"].split() if f["words"] else [],
                "machine": f["machine"], "status": f["status"], "created": f["created"],
                "triggered": f["triggered"], "reason": f["reason"]}

    # ---------- create, list and remove ----------

    def create(self, phrase: str, channel: str = "") -> dict:
        d = interpret(phrase, self.clock(), self.machines)
        now = self._now()
        with self.db.cursor() as cur:
            cur.execute(
                "INSERT INTO reminders (text, kind, at, context, words, machine, status, created, channel) "
                "VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
                (d["text"], d["kind"], d["at"], d["context"], " ".join(d["words"]), d["machine"], now, channel))
            id_ = cur.lastrowid
        return self.one(id_)

    def one(self, id_: int) -> dict:
        with self.db.cursor() as cur:
            f = cur.execute("SELECT * FROM reminders WHERE id = ?", (id_,)).fetchone()
        if not f:
            raise ErrorReminder(f"I do not have reminder no. {id_}")
        return self._row(f)

    def active(self) -> list[dict]:
        """Pending ones and those fired in the last hours, in order."""
        self.due()
        since = (self.clock() - timedelta(hours=HOURS_VISIBLE)).isoformat(timespec="seconds")
        with self.db.cursor() as cur:
            rows = cur.execute(
                "SELECT * FROM reminders WHERE status = 'pending' OR (status = 'notified' AND triggered >= ?) "
                "ORDER BY status = 'pending', triggered DESC, at = '', at, id", (since,)).fetchall()
        return [self._row(f) for f in rows]

    def remove(self, id_: int) -> dict:
        """Marks it as finished (it is not deleted: it stays in the table as "taken_off")."""
        r = self.one(id_)
        if r["status"] not in ("pending", "notified"):
            raise ErrorReminder(f"Reminder no. {id_} was already removed")
        with self.db.cursor() as cur:
            cur.execute("UPDATE reminders SET status = 'taken_off' WHERE id = ?", (id_,))
        return {**r, "status": "taken_off", "status_before": r["status"]}

    def reactivate(self, id_: int, status: str = "pending") -> dict:
        """Undoes "remove": back to pending (or to notified, if it had already fired)."""
        r = self.one(id_)
        if r["status"] != "taken_off":
            raise ErrorReminder(f"Reminder no. {id_} is not removed")
        status = status if status in ("pending", "notified") else "pending"
        with self.db.cursor() as cur:
            cur.execute("UPDATE reminders SET status = ? WHERE id = ?", (status, id_))
        return {**r, "status": status}

    # ---------- triggers ----------

    def _fire(self, ids: list[int], reason: str) -> list[dict]:
        if not ids:
            return []
        now = self._now()
        with self.db.cursor() as cur:
            for i in ids:
                cur.execute("UPDATE reminders SET status = 'notified', triggered = ?, reason = ? "
                            "WHERE id = ? AND status = 'pending'", (now, reason[:120], i))
        return [self.one(i) for i in ids]

    def due(self) -> list[dict]:
        """Timed ones whose time has come."""
        with self.db.cursor() as cur:
            rows = cur.execute("SELECT id FROM reminders WHERE status = 'pending' AND kind = 'hour' "
                                "AND at <= ?", (self._now(),)).fetchall()
        return self._fire([f["id"] for f in rows], "hour")

    def pending_items_ids(self) -> set[int]:
        with self.db.cursor() as cur:
            return {f["id"] for f in cur.execute("SELECT id FROM reminders WHERE status = 'pending'")}

    def event(self, text: str, reason: str = "", only: set[int] | None = None) -> list[dict]:
        """Something happened (a message, a tool, opening the workshop). Whatever matches fires."""
        tokens = set(normalize(text).split())
        if not tokens:
            return []
        with self.db.cursor() as cur:
            rows = cur.execute("SELECT id, words FROM reminders WHERE status = 'pending' "
                                "AND kind = 'context'").fetchall()
        ids = [f["id"] for f in rows if (only is None or f["id"] in only)
               and f["words"] and all(fits(p, tokens) for p in f["words"].split())]
        return self._fire(ids, reason or text[:120])

    def observe_machines(self, status: dict[str, bool]) -> list[dict]:
        """Measured state of the machines: "when I turn on X" fires when it goes from off to on."""
        powered = [n for n, v in status.items() if v and self._powered.get(n) is False]
        self._powered.update({n: bool(v) for n, v in status.items()})
        if not powered:
            return []
        with self.db.cursor() as cur:
            rows = cur.execute("SELECT id, machine FROM reminders WHERE status = 'pending' "
                                "AND kind = 'machine'").fetchall()
        ids = [f["id"] for f in rows if f["machine"] in powered]
        return self._fire(ids, "turned on: " + ", ".join(powered))

    # ---------- output ----------

    def alerts(self) -> list[dict]:
        """Those fired and still visible, as urgent alerts (they pop up once)."""
        return [{"machine": f"reminder {r['id']}", "level": "alert", "priority": "urgent",
                 "message": f"Reminder: {r['text']}"} for r in self.active() if r["status"] == "notified"]


def describe(r: dict) -> str:
    """Short sentence for lists and confirmations."""
    if r["kind"] == "hour":
        c = r["at"]
        return f'no. {r["id"]}: "{r["text"]}" on {c[8:10]}/{c[5:7]} at {c[11:16]}'
    if r["kind"] == "machine":
        return f'no. {r["id"]}: "{r["text"]}" when {r["machine"]} turns on'
    return f'no. {r["id"]}: "{r["text"]}" when {r["context"]}'


def text_fired(listing: list[dict]) -> str:
    if not listing:
        return ""
    return "\nReminder: " + "\nReminder: ".join(r["text"] for r in listing)
