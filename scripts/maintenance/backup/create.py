"""Creates an encrypted backup and copies it to the vault."""

from __future__ import annotations

import io
import json
import os
import shutil
import sqlite3
import sys
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path

from .common import ErrorBackup, checksum_file, ensure_key, openssl, sha256

VERSION = 1


def copy_sqlite(origin: Path) -> bytes:
    """Consistent copy of a SQLite database in use (backup API), as bytes."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "copy.sqlite3"
        source = sqlite3.connect(f"file:{origin}?mode=ro", uri=True)
        try:
            dst = sqlite3.connect(target)
            source.backup(dst)
            dst.close()
        finally:
            source.close()
        return target.read_bytes()


def gather(paths: dict) -> list[tuple[str, Path, bytes]]:
    """[(name inside the backup, original path, content)] of everything that exists."""
    data: Path = paths["data"]
    parts = []
    for name, path in (("env/.env", paths["env"]), ("agent/agent.env", paths["agent"]),
                       ("watchdog/watchdog.env", paths["watchdog"]),
                       ("compose/docker-compose.yml", paths.get("compose"))):
        if path is not None and path.is_file():
            parts.append((name, path, path.read_bytes()))
    db = data / "white.sqlite3"
    if not db.is_file():
        raise ErrorBackup(f"I can't find the database {db}")
    parts.append(("data/white.sqlite3", db, copy_sqlite(db)))
    for extra in sorted(data.glob("strongbox*")) + sorted((data / "logs").glob("*")):
        if extra.is_file():
            parts.append((f"data/{extra.relative_to(data)}", extra, extra.read_bytes()))
    return parts


def _add(tar: tarfile.TarFile, name: str, content: bytes, mtime: float) -> None:
    info = tarfile.TarInfo(name)
    info.size, info.mode, info.mtime = len(content), 0o600, int(mtime)
    tar.addfile(info, io.BytesIO(content))


def create(paths: dict, now: datetime | None = None) -> Path:
    now = now or datetime.now().astimezone()
    key, fresh = ensure_key(paths["backups"])
    parts = gather(paths)
    manifest = {"version": VERSION, "date": now.isoformat(timespec="seconds"), "files": []}
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, path, content in parts:
            st = path.stat()
            manifest["files"].append({
                "name": name, "origin": str(path), "sha256": sha256(content), "size": len(content),
                "uid": st.st_uid, "gid": st.st_gid, "mode": st.st_mode & 0o7777})
            _add(tar, name, content, st.st_mtime)
        _add(tar, "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1).encode(), now.timestamp())
    encrypted = openssl(["-e", "-salt"], buffer.getvalue(), key)
    target = paths["backups"] / f"white-{now:%Y%m%d-%H%M%S}.tar.gz.enc"
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(encrypted)
    checksum_file(target).write_text(f"{sha256(encrypted)}  {target.name}\n")
    print(f"Backup created: {target} ({len(encrypted) / 1024:.0f} KB, {len(parts)} files).")
    if fresh:
        print(f"NEW key in {key}. Keep a copy of it on another machine; it is not shown here.")
    copy_to_vault(paths, target)
    return target


def copy_to_vault(paths: dict, backup: Path) -> bool:
    """Copies the .enc and its .sha256 (never the key) to the vault. Not fatal if it can't."""
    vault = paths.get("vault")
    if not vault:
        return False
    try:
        vault.mkdir(parents=True, exist_ok=True)
        for f in (backup, checksum_file(backup)):
            # copyfile and not copy2: some ACLs do not allow copying the permissions.
            shutil.copyfile(f, vault / f.name)
    except OSError as exc:
        print(f"Warning: it could not be copied to the vault ({exc}).", file=sys.stderr)
        return False
    print(f"Copied to {vault}.")
    return True
