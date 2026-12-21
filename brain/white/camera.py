"""The server's camera as seen from the brain: client of the `camera` service and image settings.

The image only passes through here on its way to the panel (with a token); it is never stored or
logged. The settings (rotate and flip) are stored, in `data/camera.json`; the panel applies them.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

SETTINGS_DEFAULT = {"turn": 0, "flip_h": False, "flip_v": False, "size": 1}


class WithoutCamera(Exception):
    pass


class Camera:
    def __init__(self, url: str, token: str, dir_data: Path):
        self.url = url.rstrip("/")
        self.token = token
        self.file = Path(dir_data) / "camera.json"

    def _ask(self, path: str, method: str = "GET") -> bytes:
        request = urllib.request.Request(self.url + path, method=method,
                                          headers={"Authorization": "Bearer " + self.token})
        try:
            with urllib.request.urlopen(request, timeout=5) as r:
                return r.read()
        except (urllib.error.URLError, OSError) as e:
            raise WithoutCamera(type(e).__name__) from e

    def lit(self) -> bool:
        return bool(json.loads(self._ask("/status"))["lit"])

    def put(self, turn_on: bool) -> bool:
        return bool(json.loads(self._ask("/turn_on" if turn_on else "/turn_off", "POST"))["lit"])

    def photo(self) -> bytes:
        return self._ask("/photo.jpg")

    def settings(self) -> dict:
        try:
            saved_items = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved_items = {}
        return {**SETTINGS_DEFAULT, **{c: saved_items[c] for c in SETTINGS_DEFAULT if c in saved_items}}

    def adjust(self, changes: dict) -> dict:
        new = self.settings()
        if "turn" in changes:
            if changes["turn"] not in (0, 90, 180, 270):
                raise ValueError("The rotation must be 0, 90, 180 or 270")
            new["turn"] = changes["turn"]
        if "size" in changes:
            if changes["size"] not in (1, 2, 3, 4):
                raise ValueError("The size must be 1, 2, 3 or 4")
            new["size"] = changes["size"]
        for c in ("flip_h", "flip_v"):
            if c in changes:
                new[c] = bool(changes[c])
        temporal = self.file.with_suffix(".tmp")
        temporal.write_text(json.dumps(new), encoding="utf-8")
        os.replace(temporal, self.file)
        return new
