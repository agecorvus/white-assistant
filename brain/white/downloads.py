"""Downloads to install White on the PCs: the desktop app and the screen watcher, as zip files.

The folders arrive mounted read-only (docker-compose: apps/desktop and agents/screen under
/app/downloads/<name>). Only code and examples are packed: never a `.env`, a real `.ini` or
anything outside the list of extensions. It requires the administrator token.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

DOWNLOADS = {
    "desktop": "White on the desktop (always-on-top orb, voice and one window per monitor)",
    "screen": "Screen watcher (White looks at the active window to warn you about errors)",
    "windows_agent": "Windows agent (reports and, if you allow it, shuts down, restarts, locks or opens apps; PowerShell only with permission)",
    "usb": "Portable White for a USB stick (Windows, nothing to install; ~130 MB)",
}
# Downloads that arrive already packed (a script builds them; not zipped on the fly).
COMPLETED = {"usb": "White-USB.zip"}


def path_done(root: Path, name: str) -> Path | None:
    """The ready-made zip for `name` (e.g. the USB one, in root/usb/), or None."""
    if name not in COMPLETED:
        return None
    f = (root / name / COMPLETED[name]).resolve()
    return f if f.is_file() and f.is_relative_to(root.resolve()) else None
EXTENSIONS = {".py", ".js", ".html", ".css", ".md", ".ps1", ".bat", ".sh", ".txt", ".example", ".svg"}


def pack(root: Path, name: str) -> bytes | None:
    """Zip of root/name (with the folder "white-<name>" inside) or None if it does not exist."""
    if name not in DOWNLOADS or name in COMPLETED:
        return None
    base = (root / name).resolve()
    if not base.is_dir() or not base.is_relative_to(root.resolve()):
        return None
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(base.rglob("*")):
            rel = f.relative_to(base)
            if (not f.is_file() or f.is_symlink() or f.suffix.lower() not in EXTENSIONS
                    or any(p.startswith(".") or p == "__pycache__" for p in rel.parts)
                    or f.name.endswith((".env", ".ini"))):
                continue
            z.write(f, f"white-{name}/{rel.as_posix()}")
    return buf.getvalue()
