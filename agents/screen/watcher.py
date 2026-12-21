"""The loop: looks at the active window, decides whether it may capture and tells White."""

from __future__ import annotations

import platform
import queue
import sys
import threading
import time
import urllib.error

from brain_client import Brain
from images import fingerprint, png
from privacy import extra_words, is_private

if platform.system() == "Windows":
    import capture_windows as capture
else:
    import capture_linux as capture


class Watcher:
    def __init__(self, cfg: dict):
        self.brain = Brain(cfg.get("WHITE_URL", "http://192.168.1.10:8700"), cfg.get("AGENT_TOKEN", ""))
        self.interval = max(2.0, float(cfg.get("INTERVAL") or "3"))
        self.private_words = extra_words(cfg.get("PRIVATE_WORDS", ""))
        self.status = queue.Queue()     # (text, color, alert) for the indicator
        self.looking = None
        self._last = b""
        self._stop_now = threading.Event()
        self._stopped_in = 0.0            # after stopping here, an old "looking" from the brain is ignored

    def is_private(self, v) -> bool:
        return is_private(v.title or "", v.process, self.private_words)

    def stop(self) -> None:
        """Shortcut or click: stop looking at once, even if the brain is slow to answer."""
        self.looking = False
        self._stopped_in = time.time()
        self._stop_now.set()
        self.status.put(("○ White is not looking", "#8a949e", ""))
        threading.Thread(target=self._stop_remote, daemon=True).start()

    def _stop_remote(self):
        try:
            self.brain.stop()
        except (OSError, urllib.error.URLError) as e:
            print(f"could not tell the brain: {e}", file=sys.stderr)

    def step(self) -> None:
        v = capture.active_window()
        pause = ("locked" if v.locked else
                 "private" if v.title is None or self.is_private(v) else "")
        if pause or not self.looking:
            r = self.brain.heartbeat(pause)
            self.looking = r.get("looking", False) and time.time() - self._stopped_in > 10
            if not self.looking:
                self.status.put(("○ White is not looking", "#8a949e", ""))
            elif v.title is None and not v.locked:
                self.status.put(("❚❚ unknown window", "#ffb84d", ""))
            else:
                self.status.put(("❚❚ private: not looking", "#ffb84d", ""))
            self._last = b""
            return
        cap = capture.grab(v)
        if not cap:
            self.brain.heartbeat()
            return
        w, h, data = cap
        signature = fingerprint(data)
        if signature == self._last:
            self.brain.heartbeat()
            self.status.put(("● White is looking", "#00e5ff", None))
            return
        self._last = signature
        image = png(w, h, data) if w else data
        del data
        if self._stop_now.is_set():       # the shortcut was pressed while capturing: not sent
            return
        r = self.brain.capture(image, v.process)
        self.looking = r.get("looking", False)
        alert = ""
        if r.get("new_items"):
            a = r["new_items"][0]
            alert = ("⚠ " if a["kind"] == "safety" else "✖ ") + a["advice"]
        self.status.put(("● White is looking" if self.looking else "○ White is not looking",
                         "#00e5ff" if self.looking else "#8a949e", alert or None))

    def loop(self) -> None:
        while True:
            self._stop_now.clear()
            try:
                self.step()
            except (OSError, urllib.error.URLError, ValueError) as e:
                self.status.put(("⚠ no connection to White", "#ff6b6b", None))
                print(f"error: {e}", file=sys.stderr)
            time.sleep(self.interval if self.looking else 5)
