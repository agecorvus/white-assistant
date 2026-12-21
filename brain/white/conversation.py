"""Conversation history shared by every device.

Kept in SQLite: if you talk from the PC and carry on from the phone, White sees
the same thing. Claude only gets the last few turns (few tokens).
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from .db import BaseData


class Conversation:
    def __init__(self, db: BaseData, zone_hourly: str):
        self.db = db
        self.zone = ZoneInfo(zone_hourly)

    def note(self, role: str, text: str, channel: str, via: str = "") -> None:
        ts = datetime.now(self.zone).isoformat(timespec="seconds")
        with self.db.cursor() as cur:
            cur.execute(
                "INSERT INTO conversation (ts, role, channel, text, via) VALUES (?,?,?,?,?)",
                (ts, role, channel, text[:4000], via),
            )

    def latest(self, n: int = 50) -> list[dict]:
        with self.db.cursor() as cur:
            cur.execute("SELECT * FROM conversation ORDER BY id DESC LIMIT ?", (n,))
            rows = [dict(f) for f in cur.fetchall()]
        return list(reversed(rows))

    def for_claude(self, turns: int = 6) -> list[dict]:
        """Last turns in the API message format, alternating roles
        and starting with the user (the API requires it)."""
        messages: list[dict] = []
        for f in self.latest(turns * 2):
            role = "user" if f["role"] == "user" else "assistant"
            if messages and messages[-1]["role"] == role:
                messages[-1]["content"] += "\n" + f["text"]
            else:
                messages.append({"role": role, "content": f["text"]})
        while messages and messages[0]["role"] != "user":
            messages.pop(0)
        return messages

    def delete(self) -> int:
        with self.db.cursor() as cur:
            cur.execute("DELETE FROM conversation")
            return cur.rowcount
