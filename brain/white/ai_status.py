"""Claude API failures.

If Claude does not answer (no internet, overloaded server, wrong key...),
White does not go silent:

- Simple commands still work through the rules (they never come through here).
- A command that needed AI gets a clear answer: what happened, what had already
  been done if it was halfway through, and when it will retry.
- Retries wait longer each time. Within one command the SDK already retries
  (max_retries=2, with a wait). Between commands, this "circuit breaker" avoids
  hammering the API: after a failure it waits 30 s, then 1 min, 2, 4... up to
  15 min. While waiting it does not even try: it answers at once.
- While the AI is down there is an important alert in the alert list. It goes
  away on the first success and White says it is back.

The state is kept in the `settings` table so it survives a restart.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .db import BaseData

WAIT_INITIAL_S = 30
WAIT_MAXIMUM_S = 15 * 60
KEY = "ai_down"
MACHINE_ALERT = "white · AI"


def classify(error: Exception) -> tuple[str, bool]:
    """(readable reason, does it count as an outage?) from an SDK exception.

    It looks at the class name and HTTP code to avoid importing `anthropic`
    here (without a key, White never loads it).
    """
    names = {c.__name__ for c in type(error).__mro__}
    code = getattr(error, "status_code", None)
    if "APITimeoutError" in names:
        return "Claude is taking too long to answer", True
    if "APIConnectionError" in names:
        return "there is no connection to Claude (is the internet down?)", True
    if code == 429:
        return "Claude is asking me to wait (too many requests)", True
    if code in (401, 403):
        return "the Claude key is wrong or lacks permission", True
    if code == 529 or (isinstance(code, int) and code >= 500):
        return "Claude's servers are overloaded or down", True
    if "APIStatusError" in names or "APIError" in names:
        # 400, 404...: almost always our own mistake, not an outage.
        return f"Claude rejected the request (error {code or '?'})", False
    return "unexpected error while talking to Claude", False


class StatusAI:
    def __init__(self, db: BaseData, zone: str, clock=None):
        self.db = db
        self.zone = ZoneInfo(zone)
        self.clock = clock or (lambda: datetime.now(self.zone))

    def _read(self) -> dict | None:
        with self.db.cursor() as cur:
            f = cur.execute("SELECT value FROM settings WHERE key = ?", (KEY,)).fetchone()
        if not f or not f["value"]:
            return None
        try:
            return json.loads(f["value"])
        except ValueError:
            return None

    def _save(self, status: dict | None) -> None:
        value = json.dumps(status, ensure_ascii=False) if status else ""
        with self.db.cursor() as cur:
            cur.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (KEY, value))

    def down(self) -> dict | None:
        """{since, failures, reason, next} if the AI is down; None if it is fine."""
        return self._read()

    def wait_for_s(self) -> int:
        """Seconds left before a retry is allowed (0 = right now)."""
        e = self._read()
        if not e:
            return 0
        missing = (datetime.fromisoformat(e["proximo"]) - self.clock()).total_seconds()
        return max(0, int(missing + 0.999))

    def failure(self, reason: str) -> int:
        """Notes a failure and returns the seconds to wait until the next attempt."""
        now = self.clock()
        e = self._read() or {"since": now.isoformat(timespec="seconds"), "failures": 0}
        e["failures"] += 1
        wait = min(WAIT_INITIAL_S * 2 ** (e["failures"] - 1), WAIT_MAXIMUM_S)
        e["reason"] = reason
        e["proximo"] = (now + timedelta(seconds=wait)).isoformat(timespec="seconds")
        self._save(e)
        return wait

    def success(self) -> bool:
        """Claude answered. Returns True if it was down before (to say it is back)."""
        if self._read():
            self._save(None)
            return True
        return False

    def alerts(self) -> list[dict]:
        e = self._read()
        if not e:
            return []
        return [{"machine": MACHINE_ALERT, "level": "alert", "priority": "important",
                 "message": f"No AI since {e['since'][11:16]}: {e['reason']}. "
                            "Simple commands still work."}]


def text_wait(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} s"
    return f"{(seconds + 59) // 60} min"
