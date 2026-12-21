"""White's states: on, resting and off.

- on: everything active (voice, screen watching, alerts).
- resting ("night mode"): voice and watching are silent; White only reacts to its
  name, and serious alerts arrive through Telegram without sound.
- off: White does nothing except recognise the wake-up phrase (a minimal listening
  program, see agents/listen/).

The state is kept on disk (status_white.json) and recovered after a restart. Every
change goes to the action log.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

ON, IDLE, OFF = "on", "idle", "off"
STATES = (ON, IDLE, OFF)


class States:
    def __init__(self, dir_data, log=None, screen=None):
        self.file = Path(dir_data) / "status_white.json"
        self.log = log
        self.screen = screen   # it is told to stop watching when leaving the "on" state
        self._lock = threading.Lock()
        self._status = ON
        self._since = time.time()
        self._load()

    def _load(self) -> None:
        try:
            d = json.loads(self.file.read_text(encoding="utf-8"))
            if d.get("status") in STATES:
                self._status = d["status"]
                self._since = float(d.get("since", self._since))
        except (OSError, ValueError, TypeError):
            pass   # missing or damaged file: start switched on

    def _save(self) -> None:
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.file.with_suffix(".tmp")
            tmp.write_text(json.dumps({"status": self._status, "since": self._since}), encoding="utf-8")
            tmp.replace(self.file)
        except OSError:
            pass

    # ---- query ----
    def status(self) -> str:
        return self._status

    def info(self) -> dict:
        return {"status": self._status, "since": self._since}

    def silence(self) -> bool:
        """True if voice and watching must keep quiet (resting or off)."""
        return self._status != ON

    # ---- change ----
    def put(self, status: str, who: str = "system", channel: str = "internal") -> str:
        if status not in STATES:
            raise ValueError(f"Unknown state: {status}")
        with self._lock:
            before = self._status
            self._status = status
            self._since = time.time()
            self._save()
        if status != ON and self.screen is not None:
            try:
                self.screen.put(False)   # no eyes while resting or off
            except Exception:
                pass
        if self.log is not None:
            self.log.note("change_status", who, channel, {"de": before, "a": status},
                                 f"White goes from {before} to {status}")
        return before
