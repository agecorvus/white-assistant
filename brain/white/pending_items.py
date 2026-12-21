"""Actions waiting for confirmation.

Flow: sensitive tool -> stored here as "pending" -> the user presses Confirm (or
says "yes") -> it runs exactly ONCE -> it is logged. If nobody answers within
MINUTES_PENDING, it expires and can no longer run.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .db import BaseData


class PendingItems:
    def __init__(self, db: BaseData, zone_hourly: str, minutes: int, clock=None):
        self.db = db
        self.zone = ZoneInfo(zone_hourly)
        self.minutes = minutes
        self._clock = clock or (lambda: datetime.now(self.zone))

    def create(self, tool: str, params: dict, summary: str, who: str, channel: str) -> int:
        now = self._clock()
        with self.db.cursor() as cur:
            cur.execute(
                "INSERT INTO pending_items (ts, expires, tool, parameters, summary, who, channel) "
                "VALUES (?,?,?,?,?,?,?)",
                (now.isoformat(timespec="seconds"),
                 (now + timedelta(minutes=self.minutes)).isoformat(timespec="seconds"),
                 tool, json.dumps(params, ensure_ascii=False), summary, who, channel),
            )
            return cur.lastrowid

    def _expire(self) -> None:
        now = self._clock().isoformat(timespec="seconds")
        with self.db.cursor() as cur:
            cur.execute(
                "UPDATE pending_items SET status='expired' WHERE status='pending' AND expires < ?",
                (now,),
            )

    def open_ones(self) -> list[dict]:
        self._expire()
        with self.db.cursor() as cur:
            cur.execute("SELECT * FROM pending_items WHERE status='pending' ORDER BY id DESC")
            rows = [dict(f) for f in cur.fetchall()]
        for f in rows:
            f["parameters"] = json.loads(f["parameters"])
        return rows

    def last_opened(self) -> dict | None:
        open_ones = self.open_ones()
        return open_ones[0] if open_ones else None

    def take(self, id_: int) -> dict | None:
        """Moves a pending action to "running" atomically. If it was no longer
        pending (confirmed twice, cancelled, expired) it returns None."""
        self._expire()
        with self.db.cursor() as cur:
            cur.execute(
                "UPDATE pending_items SET status='running' WHERE id=? AND status='pending'", (id_,)
            )
            if cur.rowcount != 1:
                return None
            cur.execute("SELECT * FROM pending_items WHERE id=?", (id_,))
            row = dict(cur.fetchone())
        row["parameters"] = json.loads(row["parameters"])
        return row

    def close(self, id_: int, status: str, result: str = "") -> None:
        with self.db.cursor() as cur:
            cur.execute(
                "UPDATE pending_items SET status=?, result=? WHERE id=?", (status, result[:2000], id_)
            )

    def cancel(self, id_: int) -> bool:
        with self.db.cursor() as cur:
            cur.execute(
                "UPDATE pending_items SET status='cancelled' WHERE id=? AND status='pending'", (id_,)
            )
            return cur.rowcount == 1
