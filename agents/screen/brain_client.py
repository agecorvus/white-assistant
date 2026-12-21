"""The calls the watcher makes to White (with the token of this PC)."""

from __future__ import annotations

import json
import urllib.request


class Brain:
    def __init__(self, url: str, token: str):
        self.url, self.token = url.rstrip("/"), token

    def _ask(self, path: str, data: bytes | None = None, kind="application/json", extra=None) -> dict:
        headers = {"Authorization": f"Bearer {self.token}", "Content-Type": kind, **(extra or {})}
        req = urllib.request.Request(self.url + path, data=data if data is not None else b"{}", headers=headers,
                                     method="POST")
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")

    def heartbeat(self, pause="") -> dict:
        return self._ask("/api/screen/heartbeat", json.dumps({"pause": pause}).encode())

    def capture(self, image: bytes, app: str) -> dict:
        return self._ask("/api/screen/capture", image, "image/png", {"X-App": app.encode("ascii", "ignore").decode()})

    def stop(self) -> dict:
        return self._ask("/api/screen/stop")
