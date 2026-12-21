"""Paths, constants and encryption shared by the backup modules."""

from __future__ import annotations

import hashlib
import os
import secrets
import subprocess
from datetime import date, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
CIPHER = ["-aes-256-cbc", "-pbkdf2", "-iter", "600000", "-md", "sha256"]
CONTAINERS = ("white-brain", "white-query")
PATTERN = "white-*.tar.gz.enc"


class ErrorBackup(RuntimeError):
    pass


def read_env(path: Path) -> dict[str, str]:
    """Only the plain KEY=value lines of the .env file."""
    values = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.lstrip().startswith("#"):
                values[key.strip()] = value.strip().strip("\"'")
    return values


def default_paths(repo: Path = REPO) -> dict[str, Path]:
    """Where everything lives, taken from the .env (relative folders hang from the repository)."""
    env = read_env(repo / ".env")

    def folder(name: str, default: str) -> Path:
        return (repo / (env.get(name) or default)).resolve()

    data = folder("WHITE_DIR_DATA", "./data")
    return {
        "data": data,
        "backups": folder("WHITE_DIR_BACKUPS", "./backups"),
        "env": repo / ".env",
        "compose": repo / "docker-compose.yml",
        "agent": repo / "agents" / "status" / "agent.env",
        "watchdog": repo / "agents" / "watchdog" / "watchdog.env",
        # Second place: only the encrypted file, never the key.
        "vault": folder("WHITE_DIR_VAULT", "./vault") / "80-White" / "backups",
    }


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def checksum_file(backup: Path) -> Path:
    return Path(f"{backup}.sha256")


def openssl(args: list[str], data: bytes, key: Path) -> bytes:
    r = subprocess.run(["openssl", "enc", *args, *CIPHER, "-pass", f"file:{key}"],
                       input=data, capture_output=True, timeout=300)
    if r.returncode != 0:
        raise ErrorBackup("openssl failed (wrong key or damaged backup?): "
                          + r.stderr.decode(errors="replace").strip()[:200])
    return r.stdout


def ensure_key(backups: Path) -> tuple[Path, bool]:
    """Returns (path of the key, whether it is new). Created with permissions 600."""
    backups.mkdir(parents=True, exist_ok=True)
    os.chmod(backups, 0o700)
    key = backups / ".key"
    if key.exists():
        return key, False
    fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(secrets.token_urlsafe(48))
    return key, True


def date_of(backup: Path) -> date | None:
    try:
        return datetime.strptime(backup.name[len("white-"):][:8], "%Y%m%d").date()
    except ValueError:
        return None


def choose(paths: dict, which: str) -> Path:
    """"last" or the path of a backup."""
    if which != "last":
        return Path(which)
    backups = sorted(paths["backups"].glob(PATTERN))
    if not backups:
        raise ErrorBackup(f"There are no backups in {paths['backups']}")
    return backups[-1]
