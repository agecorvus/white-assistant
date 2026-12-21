"""Programs on the Windows PC: search and install with winget (Microsoft's).

White never installs anything unless you confirm it by TYPING "yes" in the small window (voice
doesn't count: anyone in the room could say it). It searches first and tells you what it found
(name, id and version); exactly that id is installed (`--exact`).

`read_table` is pure so that it can be tested without Windows.
"""

from __future__ import annotations

import platform
import re
import shutil
import subprocess

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{1,120}$")


def available() -> bool:
    return platform.system() == "Windows" and shutil.which("winget") is not None


def read_table(text: str) -> list[dict]:
    """Turns the `winget search` table into [{name, id, version}] (columns by position)."""
    # winget draws a progress bar with \r before the table: keep the end of each line.
    lines = [l.split("\r")[-1].rstrip() for l in text.replace("\r\n", "\n").split("\n")]
    for i, l in enumerate(lines):
        if set(l.strip()) == {"-"} and i > 0:
            header = lines[i - 1]
            cols = [m.start() for m in re.finditer(r"\S+", header)]
            if len(cols) < 3:
                return []
            res = []
            for row in lines[i + 1:]:
                if not row.strip():
                    continue
                chunks = [row[a:b].strip() for a, b in zip(cols, cols[1:] + [None])]
                if len(chunks) >= 3 and _ID.match(chunks[1] or ""):
                    res.append({"name": chunks[0], "id": chunks[1], "version": chunks[2]})
            return res
    return []


def search(name: str) -> list[dict]:
    r = subprocess.run(["winget", "search", "--name", name, "--accept-source-agreements",
                        "--disable-interactivity"], capture_output=True, text=True, timeout=90,
                       encoding="utf-8", errors="replace")
    return read_table(r.stdout)[:5]


def install(id_: str) -> tuple[bool, str]:
    if not _ID.match(id_):
        return False, "invalid id"
    r = subprocess.run(["winget", "install", "--id", id_, "--exact", "--silent", "--accept-package-agreements",
                        "--accept-source-agreements", "--disable-interactivity"],
                       capture_output=True, text=True, timeout=1800, encoding="utf-8", errors="replace")
    output = (r.stdout + r.stderr).strip()
    return r.returncode == 0, output[-400:]


def search_installed(name: str) -> list[dict]:
    """Installed programs whose name contains `name` (winget list)."""
    r = subprocess.run(["winget", "list", "--name", name, "--accept-source-agreements",
                        "--disable-interactivity"], capture_output=True, text=True, timeout=90,
                       encoding="utf-8", errors="replace")
    return read_table(r.stdout)[:5]


def uninstall(id_: str) -> tuple[bool, str]:
    if not _ID.match(id_):
        return False, "invalid id"
    r = subprocess.run(["winget", "uninstall", "--id", id_, "--exact", "--silent",
                        "--accept-source-agreements", "--disable-interactivity"],
                       capture_output=True, text=True, timeout=1800, encoding="utf-8", errors="replace")
    output = (r.stdout + r.stderr).strip()
    return r.returncode == 0, output[-400:]
