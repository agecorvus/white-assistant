"""Settings of the desktop app: where they live and how desktop.ini is read."""

from __future__ import annotations

import configparser
import os
import platform
from pathlib import Path

import portable

YES = ("yes", "1", "true", "on")
NO = ("no", "0", "false", "off")


def folder_config() -> Path:
    """%APPDATA%\\White on Windows, ~/.config/white on Linux, <USB>/data in portable mode."""
    if portable.root():
        return portable.root() / "data"
    if platform.system() == "Windows":
        return Path(os.environ.get("APPDATA", Path.home())) / "White"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "white"


def read_config(path: Path | None = None) -> dict:
    """desktop.ini -> dict. Without a file, the defaults."""
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str  # keep the capitals in the names of the applications
    path = path or folder_config() / "desktop.ini"
    if path.exists():
        cp.read(path, encoding="utf-8")
    j = cp["white"] if cp.has_section("white") else {}

    def text(key: str, default: str = "") -> str:
        return j.get(key, default).strip()

    monitor = text("monitor_workshop")
    return {
        "url": text("url", "http://192.168.1.10:8700"),
        "url_outside": text("url_outside"),   # behind Cloudflare Access, for use away from home
        "name": text("name"),
        "language": text("language", "en-US"),
        "model": text("model_whisper", "small"),
        "microphone": text("microphone") or None,
        "monitor": int(monitor) - 1 if monitor.isdigit() else None,
        # The microphone and speakers of this PC stay OFF unless audio_local = yes: the
        # recommended voice setup is one satellite at home (agents/voice), not every PC.
        "audio_local": text("audio_local", "no").lower() in YES,
        "ear": text("ear", "yes").lower() not in NO,
        "greet": text("greet", "yes").lower() not in NO,
        "update": text("update", "yes").lower() not in NO,
        # Running commands needs a typed "yes"; this also accepts a spoken one.
        "spoken_yes": text("spoken_yes", "no").lower() in YES,
        "apps": dict(cp["apps"]) if cp.has_section("apps") else {},
    }
