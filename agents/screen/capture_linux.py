"""Active window and screenshot on Linux, with the tools of each desktop."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile

from window import Window


def _command(*args) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=3, check=False).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""

def active_window() -> Window:
    if shutil.which("xdotool") and os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        title = _command("xdotool", "getactivewindow", "getwindowname")
        pid = _command("xdotool", "getactivewindow", "getwindowpid")
    elif shutil.which("kdotool"):
        title = _command("kdotool", "getactivewindow", "getwindowname")
        pid = _command("kdotool", "getactivewindow", "getwindowpid")
    else:
        return Window(title=None)          # unknown window in front: do not look
    process = ""
    if pid.isdigit():
        try:
            with open(f"/proc/{pid}/comm") as f:
                process = f.read().strip()
        except OSError:
            pass
    return Window(title, process)

def grab(v: Window) -> tuple[int, int, bytes] | None:
    """On Linux the desktop tool already makes the PNG (returned with width and height 0)."""
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "c.png")
        for command in (["spectacle", "-b", "-n", "-a", "-o", path], ["gnome-screenshot", "-w", "-f", path],
                      ["grim", path], ["import", "-window", _command("xdotool", "getactivewindow") or "root", path]):
            if shutil.which(command[0]):
                subprocess.run(command, capture_output=True, timeout=10, check=False)
                if os.path.exists(path):
                    with open(path, "rb") as f:
                        return 0, 0, f.read()      # the temporary file is deleted on exit
    return None

def listen_to_shortcut(on_press) -> None:
    pass  # On Linux: a desktop shortcut that runs "screen_watcher.py --config ... --stop"
