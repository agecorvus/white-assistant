"""Undo.

"Reversible actions store how to revert themselves and I can ask to 'undo the
last thing'. Irreversible ones say so before asking for confirmation."

How it works:

- A reversible tool returns in `Result.data["undo"]`
  `{"kind", "data", "summary"}`: what has to be done to go back.
- `core._run` takes it out of the data and stores it in the `undo` table.
- "undo the last thing" (rule or tool) takes the latest available entry of the
  past 24 h and applies its kind with `APPLY`. An undo cannot be undone (there is
  no "redo"): just repeat the command.
- Tools with `irreversible=True` add "this cannot be undone" to the confirmation
  sentence.

Kinds that can be undone today: creating and removing reminders, naming a network
device, silencing the alerts, the voice, and edits to White's own code.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .db import BaseData

HOURS_UNDO = 24  # anything older is not undone: the world has changed too much


class ErrorUndo(ValueError):
    pass


def recipe(kind: str, data: dict, summary: str) -> dict:
    """What a tool puts in `data["undo"]`."""
    return {"kind": kind, "data": data, "summary": summary}


# ---------- how each kind is undone: (ctx, data) -> text ----------

def _remove_reminder(ctx, d):
    ctx.reminders.remove(int(d["id"]))
    return f"reminder no. {d['id']} removed"


def _reactivate_reminder(ctx, d):
    ctx.reminders.reactivate(int(d["id"]), d.get("status", "pending"))
    return f"reminder no. {d['id']} is active again"


def _device_previous(ctx, d):
    disp = getattr(ctx.agents, "devices", None) if ctx.agents else None
    if not disp:
        raise ErrorUndo("the device list is not available")
    disp.restore(d["mac"], d.get("name", ""), bool(d.get("known")))
    return f"device {d.get('ip') or d['mac']} is back as it was"


def _silence_previous(ctx, d):
    if not ctx.notifier:
        raise ErrorUndo("the alerts are not available")
    ctx.notifier.restore_silence(d.get("until") or "")
    return "the silence of the alerts is back as it was"


def _status_previous(ctx, d):
    e = getattr(ctx, "states", None)
    if e is None:
        raise ErrorUndo("the states are not available")
    e.put(d.get("status") or "on", ctx.who, ctx.channel)
    return f"White goes back to the state \"{d.get('status')}\""


def _voice_previous(ctx, d):
    from pathlib import Path
    f = Path(ctx.cfg.dir_data) / "voice_eleven.txt"
    if d.get("prior"):
        f.write_text(d["prior"] + "\n")
    elif f.exists():
        f.unlink()
    return "my voice goes back to the previous one"


def _restore_source(ctx, d):
    from .tools.self_edit import restore  # late import: avoids a cycle
    restore(ctx, d["path"], d["backup"])
    return f"{d['path']} is back to the previous copy (rebuild me to activate it)"


def _move_file_previous(ctx, d):
    from .tools.files import give_back  # late import: avoids a cycle
    try:
        give_back(ctx, d["origin"], d["target"])
    except (ValueError, OSError) as exc:
        raise ErrorUndo(str(exc))
    return f"\"{d['target']}\" goes back to \"{d['origin']}\""


APPLY = {
    "move_file_previous": _move_file_previous,
    "restore_source": _restore_source,
    "remove_reminder": _remove_reminder,
    "reactivate_reminder": _reactivate_reminder,
    "device_previous": _device_previous,
    "silence_previous": _silence_previous,
    "status_previous": _status_previous,
    "voice_previous": _voice_previous,
}


class Undo:
    def __init__(self, db: BaseData, zone: str, clock=None):
        self.db = db
        self.zone = ZoneInfo(zone)
        self.clock = clock or (lambda: datetime.now(self.zone))

    def save(self, tool: str, r: dict, who: str) -> int | None:
        if not isinstance(r, dict) or r.get("kind") not in APPLY:
            return None
        with self.db.cursor() as cur:
            cur.execute(
                "INSERT INTO undo (ts, tool, kind, data, summary, who, status) "
                "VALUES (?, ?, ?, ?, ?, ?, 'available')",
                (self.clock().isoformat(timespec="seconds"), tool, r["kind"],
                 json.dumps(r.get("data") or {}, ensure_ascii=False), str(r.get("summary", ""))[:300], who))
            return cur.lastrowid

    def last(self) -> dict | None:
        since = (self.clock() - timedelta(hours=HOURS_UNDO)).isoformat(timespec="seconds")
        with self.db.cursor() as cur:
            f = cur.execute("SELECT * FROM undo WHERE status = 'available' AND ts >= ? "
                            "ORDER BY id DESC LIMIT 1", (since,)).fetchone()
        if not f:
            return None
        return {**dict(f), "data": json.loads(f["data"])}

    def apply_last(self, ctx) -> tuple[bool, str]:
        """Undoes the last reversible action. Returns (ok, text)."""
        e = self.last()
        if not e:
            return False, f"I have nothing to undo from the last {HOURS_UNDO} h."
        try:
            fact = APPLY[e["kind"]](ctx, e["data"])
        except Exception as exc:  # noqa: BLE001 - reported, nothing is taken down
            self._close(e["id"], "failed")
            return False, f"I couldn't undo \"{e['summary']}\": {exc}"
        self._close(e["id"], "deshecha")
        return True, f"Undone ({e['summary']}): {fact}."

    def apply(self, ctx, id_: int) -> tuple[bool, str]:
        """Undoes a specific action by its id (from the panel's log)."""
        since = (self.clock() - timedelta(hours=HOURS_UNDO)).isoformat(timespec="seconds")
        with self.db.cursor() as cur:
            f = cur.execute("SELECT * FROM undo WHERE id = ?", (id_,)).fetchone()
        if not f:
            return False, "I can't find that action to undo it."
        if f["status"] != "available":
            return False, f"That action is already {f['status']}."
        if f["ts"] < since:
            return False, f"More than {HOURS_UNDO} h have passed: it can no longer be undone."
        try:
            fact = APPLY[f["kind"]](ctx, json.loads(f["data"]))
        except Exception as exc:  # noqa: BLE001
            self._close(id_, "failed")
            return False, f"I couldn't undo \"{f['summary']}\": {exc}"
        self._close(id_, "deshecha")
        return True, f"Undone ({f['summary']}): {fact}."

    def _close(self, id_: int, status: str) -> None:
        with self.db.cursor() as cur:
            cur.execute("UPDATE undo SET status = ? WHERE id = ?", (status, id_))
