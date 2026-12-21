"""Runs commands of the system with a time limit. Every other module goes through here."""

from __future__ import annotations

import os
import subprocess

MAX_OUTPUT = 4000


def run(command: list[str], wait: int = 10) -> str | None:
    try:
        r = subprocess.run(command, capture_output=True, text=True, timeout=wait)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 or r.stdout else None


def output(command: list[str], wait: int = 30) -> tuple[bool, str]:
    try:
        r = subprocess.run(command, capture_output=True, text=True, timeout=wait)
    except FileNotFoundError:
        return False, f"The command {command[0]} does not exist on this machine"
    except subprocess.TimeoutExpired:
        return False, f"{command[0]} took more than {wait} s"
    text = (r.stdout + r.stderr).strip()
    return r.returncode == 0, text[-MAX_OUTPUT:]


def is_truenas() -> bool:
    return os.path.exists("/usr/bin/midclt") or os.path.exists("/usr/local/bin/midclt")
