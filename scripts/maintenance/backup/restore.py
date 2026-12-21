"""Opens, checks and restores a backup."""

from __future__ import annotations

import io
import json
import os
import sqlite3
import subprocess
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path

from .common import CONTAINERS, ErrorBackup, checksum_file, choose, openssl, sha256

# Files that change with use: a difference in them is not reported.
LIVE = ("data/white.sqlite3", "data/logs/", "data/strongbox")


def open_backup(paths: dict, file: Path) -> tuple[dict, dict[str, bytes]]:
    """Decrypts and verifies. Returns (manifest, {name: content})."""
    encrypted = file.read_bytes()
    checksum = checksum_file(file)
    if checksum.is_file() and checksum.read_text().split()[0] != sha256(encrypted):
        raise ErrorBackup(f"{file.name} does not match its .sha256: the backup is damaged")
    plain = openssl(["-d"], encrypted, paths["backups"] / ".key")
    content: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(plain), mode="r:gz") as tar:
        for m in tar.getmembers():
            if not m.isfile() or m.name.startswith("/") or ".." in Path(m.name).parts:
                raise ErrorBackup(f"Suspicious entry in the backup: {m.name}")
            content[m.name] = tar.extractfile(m).read()
    manifest = json.loads(content.pop("manifest.json"))
    for f in manifest["files"]:
        if sha256(content.get(f["name"], b"")) != f["sha256"]:
            raise ErrorBackup(f"{f['name']} does not match the manifest")
    return manifest, content


def check(paths: dict, which: str = "last") -> dict:
    """Restores to a temporary folder and checks that everything can be used."""
    file = choose(paths, which)
    manifest, content = open_backup(paths, file)
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "white.sqlite3"
        db.write_bytes(content["data/white.sqlite3"])
        conn = sqlite3.connect(db)
        try:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            rows = {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
                    for t in ("parts", "actions", "conversation") if t in tables}
        finally:
            conn.close()
    if integrity != "ok":
        raise ErrorBackup(f"The database of the backup is not healthy: {integrity}")
    if b"WHITE_TOKEN=" not in content.get("env/.env", b""):
        raise ErrorBackup("The .env of the backup has no WHITE_TOKEN")
    differences = compare_with_originals(manifest, content)
    print(f"Backup {file.name} ({manifest['date']}): fine. {len(manifest['files'])} files, "
          f"{len(tables)} tables, integrity ok, rows {rows}.")
    for d in differences:
        print(f"  Note: {d}")
    return {"backup": file.name, "date": manifest["date"], "files": len(manifest["files"]),
            "tables": len(tables), "rows": rows, "integrity": integrity, "differences": differences}


def compare_with_originals(manifest: dict, content: dict) -> list[str]:
    """Differences with the current static files. Informative: it never makes the check fail."""
    differences = []
    for f in manifest["files"]:
        name = f["name"]
        if name.startswith(LIVE) or not f.get("origin"):
            continue
        try:
            current = Path(f["origin"]).read_bytes()
        except OSError:
            differences.append(f"{name}: the original no longer exists in {f['origin']}")
            continue
        if sha256(current) != sha256(content[name]):
            differences.append(f"{name}: differs from the current original (changed after the backup)")
    return differences


def running_containers() -> list[str]:
    try:
        r = subprocess.run(["docker", "ps", "--format", "{{.Names}}"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [n for n in r.stdout.split() if n in CONTAINERS]


def restore(paths: dict, which: str = "last", in_place: bool = False, target: Path | None = None,
            running=running_containers) -> list[Path]:
    """By default to a separate folder, so nothing is overwritten."""
    file = choose(paths, which)
    manifest, content = open_backup(paths, file)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    if in_place:
        return _restore_in_place(file, manifest, content, stamp, running())
    base = target or paths["backups"].parent / f"restored-{stamp}"
    written = []
    for f in manifest["files"]:
        path = base / f["name"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content[f["name"]])
        os.chmod(path, 0o600)
        written.append(path)
    print(f"Restored to {base} (nothing of White was touched). To put it in place, stop White and "
          "use --in-place.")
    return written


def _set_aside(path: Path, stamp: str) -> None:
    if path.exists():
        path.rename(path.with_name(f"{path.name}.before-restore-{stamp}"))   # nothing is lost


def _restore_in_place(file: Path, manifest: dict, content: dict, stamp: str, active: list[str]) -> list[Path]:
    if active:
        raise ErrorBackup(f"White is running ({', '.join(active)}). Stop it first "
                          "(docker compose down) to restore in place.")
    written = []
    for f in manifest["files"]:
        path = Path(f["origin"])
        path.parent.mkdir(parents=True, exist_ok=True)
        _set_aside(path, stamp)
        if path.name == "white.sqlite3":
            for rest in ("-wal", "-shm"):   # leftovers of the old database
                _set_aside(path.with_name(path.name + rest), stamp)
        path.write_bytes(content[f["name"]])
        os.chmod(path, f.get("mode", 0o600))
        try:
            os.chown(path, f.get("uid", -1), f.get("gid", -1))
        except PermissionError:
            pass
        written.append(path)
    print(f"Restored {len(written)} files in place from {file.name}. What was there is now "
          f'"*.before-restore-{stamp}". Start White: docker compose up -d')
    return written
