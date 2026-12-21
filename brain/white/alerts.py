"""Priority, grouping and quiet hours for alerts.

Alerts come from the agent reports (`agents.py`) and from the fleet
(`fleet.py`). Here they get a priority, and White decides which ones interrupt:

- **urgent**: always interrupts, quiet hours included.
- **important**: interrupts outside quiet hours. If it fires during quiet
  hours, it is shown when they end.
- **informative**: never interrupts; it only shows up in the list.

"Interrupting" means being returned by the pop-up list, which the panel (and
Telegram) shows. Each alert interrupts only once while it stays active; if it
disappears for more than an hour and returns, it interrupts again.

Quiet hours: `SILENCE=23:00-08:00` in `.env` (empty = none) and, on top of
that, "silence the alerts for 2 hours" from the chat or the panel.
"""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from .db import BaseData

PRIORITIES = ("urgent", "important", "info")
LEVEL_A_PRIORITY = {"error": "urgent", "alert": "important", "info": "info"}
HOURS_FORGETTING = 1          # an alert absent for longer than this interrupts again if it comes back
MAX_MINUTES_SILENCE = 24 * 60


class ErrorSilence(ValueError):
    """Quiet hours are malformed."""


def read_band(text: str) -> tuple[time, time] | None:
    """"23:00-08:00" -> (23:00, 08:00). Empty -> None."""
    text = (text or "").strip()
    if not text:
        return None
    m = re.fullmatch(r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})", text)
    if not m:
        raise ErrorSilence(f'SILENCE must look like 23:00-08:00, not "{text}"')
    h1, m1, h2, m2 = map(int, m.groups())
    if h1 > 23 or h2 > 23 or m1 > 59 or m2 > 59:
        raise ErrorSilence(f'Impossible time in SILENCE: "{text}"')
    return time(h1, m1), time(h2, m2)


def in_band(now: time, band: tuple[time, time] | None) -> bool:
    if not band:
        return False
    since, until = band
    if since <= until:
        return since <= now < until
    return now >= since or now < until     # cruza la medianoche


def priority(alert: dict) -> str:
    p = alert.get("priority")
    return p if p in PRIORITIES else LEVEL_A_PRIORITY.get(alert.get("level", ""), "important")


def key(alert: dict) -> str:
    """Identity of an alert without its figures: "Disk / at 86%" and "at 87%" are the same one."""
    return f"{alert.get('machine', '')}|{re.sub(r'[0-9.,]+', '#', alert.get('message', ''))}"


def sort(alerts: list[dict]) -> list[dict]:
    """Adds the priority and sorts: urgent first."""
    conn = [{**a, "priority": priority(a)} for a in alerts]
    return sorted(conn, key=lambda a: (PRIORITIES.index(a["priority"]), a.get("machine", ""), a.get("message", "")))


def group_up(alerts: list[dict]) -> list[dict]:
    """Merges the same alert from several machines into one entry."""
    groups: dict[tuple[str, str], dict] = {}
    for a in sort(alerts):
        k = (a["priority"], a.get("message", ""))
        g = groups.setdefault(k, {"priority": a["priority"], "message": a.get("message", ""), "machines": []})
        if a.get("machine") and a["machine"] not in g["machines"]:
            g["machines"].append(a["machine"])
    return list(groups.values())


def text_groups(groups: list[dict]) -> str:
    lines = []
    for g in groups:
        where = ", ".join(g["machines"]) or "?"
        lines.append(f"[{g['priority']}] {where}: {g['message']}")
    return "\n".join(lines)


class Notifier:
    """Decides which alerts interrupt and keeps the temporary silence."""

    def __init__(self, db: BaseData, zone: str, band: str = "", clock=None):
        self.db = db
        self.zone = ZoneInfo(zone)
        self.band = read_band(band)
        self.clock = clock or (lambda: datetime.now(self.zone))

    def _now(self) -> datetime:
        return self.clock()

    # ---------- silence ----------

    def mute(self, minutes: int) -> str | None:
        """Temporary silence (0 = remove it). Returns the end time in ISO, or None."""
        minutes = max(0, min(int(minutes), MAX_MINUTES_SILENCE))
        until = (self._now() + timedelta(minutes=minutes)).isoformat(timespec="seconds") if minutes else ""
        with self.db.cursor() as cur:
            cur.execute("INSERT INTO settings (key, value) VALUES ('silence_until', ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (until,))
        return until or None

    def restore_silence(self, until: str) -> None:
        """Undoes "silence": puts the end of the manual silence back as it was."""
        with self.db.cursor() as cur:
            cur.execute("INSERT INTO settings (key, value) VALUES ('silence_until', ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (until or "",))

    def _silence_manual(self) -> str | None:
        with self.db.cursor() as cur:
            f = cur.execute("SELECT value FROM settings WHERE key = 'silence_until'").fetchone()
        until = f["value"] if f else ""
        return until if until and until > self._now().isoformat(timespec="seconds") else None

    def silence(self) -> dict:
        """Whether silence is active, why (band, manual or empty), until when, and the band."""
        now = self._now()
        manual = self._silence_manual()
        band_txt = f"{self.band[0]:%H:%M}-{self.band[1]:%H:%M}" if self.band else ""
        if manual:
            return {"active": True, "reason": "manual", "until": manual, "band": band_txt}
        if in_band(now.time(), self.band):
            end = datetime.combine(now.date(), self.band[1], now.tzinfo)
            if end <= now:
                end += timedelta(days=1)
            return {"active": True, "reason": "band", "until": end.isoformat(timespec="seconds"),
                    "band": band_txt}
        return {"active": False, "reason": "", "until": None, "band": band_txt}

    # ---------- interrupciones ----------

    def new_items(self, alerts: list[dict]) -> list[dict]:
        """Alerts to pop up right now (each one only once)."""
        now = self._now().isoformat(timespec="seconds")
        silence = self.silence()["active"]
        leave = []
        with self.db.cursor() as cur:
            for a in sort(alerts):
                k = key(a)
                f = cur.execute("SELECT notified FROM alerts_seen WHERE key = ?", (k,)).fetchone()
                if not f:
                    cur.execute("INSERT INTO alerts_seen (key, first, last, notified) VALUES (?, ?, ?, 0)",
                                (k, now, now))
                    notified = 0
                else:
                    cur.execute("UPDATE alerts_seen SET last = ? WHERE key = ?", (now, k))
                    notified = f["notified"]
                if notified or a["priority"] == "info":
                    continue
                if a["priority"] == "urgent" or not silence:
                    cur.execute("UPDATE alerts_seen SET notified = 1 WHERE key = ?", (k,))
                    leave.append(a)
            # What has not appeared for a while is forgotten: if it returns, it alerts again.
            limit = (self._now() - timedelta(hours=HOURS_FORGETTING)).isoformat(timespec="seconds")
            cur.execute("DELETE FROM alerts_seen WHERE last < ?", (limit,))
        return leave
