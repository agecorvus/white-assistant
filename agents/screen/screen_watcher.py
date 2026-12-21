#!/usr/bin/env python3
"""White's screen watcher: White looks at the active window of your PC.

- Captures ONLY the active window, every INTERVAL seconds and only if it changed, and sends it to
  the brain over your LAN (with the PC's own token). Nothing is saved on the PC.
- Indicator ALWAYS visible at the top right while it looks (click = stop looking).
- Ctrl+Alt+P (Windows) stops it at once. By voice: "stop watching my screen".
- Pauses by itself with password managers, banking, logins and a locked screen: it does not even
  capture. If it cannot tell which window is in front (some Wayland desktops), it does not capture.
- Looking again is only possible from White ("watch my screen" or the panel): the PC can stop it,
  never start it.

Windows: Python 3 from python.org and nothing else (ctypes + tkinter).
Fedora: python3-tkinter and one of: spectacle (KDE), gnome-screenshot, grim, or import
(ImageMagick, X11); to know the window, xdotool (X11) or kdotool (KDE Wayland).

Usage: python screen_watcher.py --config watcher.env            (see watcher.env.example)
       python screen_watcher.py --config watcher.env --try-out  (says what it would do, sends nothing)
"""

from __future__ import annotations

import argparse
import sys
import threading

from indicator import indicator
from watcher import Watcher, capture


def read_config(path: str) -> dict:
    cfg = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                cfg[key.strip()] = value.strip().strip('"').strip("'")
    return cfg


def try_out(watcher: Watcher) -> None:
    v = capture.active_window()
    print(f"Window: {v.title!r} ({v.process}) locked={v.locked}")
    if v.locked or v.title is None or watcher.is_private(v):
        print("-> would not capture (private, locked or unknown)")
        return
    cap = capture.grab(v)
    if not cap:
        print("-> cannot capture")
    else:
        print("-> would capture" + (f" {cap[0]}x{cap[1]}" if cap[0] else ""))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--try-out", action="store_true", help="say what it would do now, without sending anything")
    ap.add_argument("--stop", action="store_true", help="tell White to stop looking (for a Linux shortcut)")
    a = ap.parse_args()
    cfg = read_config(a.config)
    watcher = Watcher(cfg)
    if a.stop:
        print(watcher.brain.stop())
        return 0
    if a.try_out:
        try_out(watcher)
        return 0
    if not cfg.get("AGENT_TOKEN"):
        print("AGENT_TOKEN is missing (this PC's OWN token: panel -> Network and agents -> Token)", file=sys.stderr)
        return 2
    capture.listen_to_shortcut(watcher.stop)
    threading.Thread(target=watcher.loop, daemon=True).start()
    indicator(watcher)
    return 0


if __name__ == "__main__":
    sys.exit(main())
