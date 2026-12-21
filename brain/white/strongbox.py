"""White's encrypted strongbox.

White has its own encrypted strongbox for the credentials it needs, separate from
the user's password manager. When it has to log in somewhere, it takes them from
there by itself. Passwords are never said aloud and never go through transcripts or
logs.

How it is made:

- A single file, `data/strongbox.enc`, encrypted with AES-256-GCM (it encrypts and
  also detects tampering). It is rewritten whole on every change, atomically and
  with permissions 600.
- The key (`STRONGBOX_KEY`, 32 bytes in base64) lives in the repository's `.env`,
  which should be on ANOTHER dataset or disk than the data. A copy of the data
  without the `.env` is no use for reading the strongbox.
- Secrets only come in through `scripts/setup/strongbox.sh` (hidden typing, through
  standard input: no chat, no history, no `ps`). The chat and the API only show the
  NAMES, the user and what it is for; never the secret.
- `use(name, purpose)` is the only way to take a secret out, and it is only for
  White's code (logging in to the router, the PC...). Every use is noted (which
  entry and what for) without the secret.
- The user's password manager is out of scope: only what the user decides to give
  White goes in here.

Use from the shell (`scripts/setup/strongbox.sh` calls it inside the container):

    python -m white.strongbox list
    python -m white.strongbox save router --user admin --purpose "Read the router's devices"  < secret
    python -m white.strongbox remove router
    python -m white.strongbox generate_key
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import secrets
import sys
import tempfile
import threading
import unicodedata
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import mask

FILE = "strongbox.enc"
HEADER = b"ZJCAJA1"          # file format; if it changes, the version changes
NAME_VALID = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,39}$")
MAX_SECRET = 4096

HOW_SAVE = ("Passwords don't go through the chat. Save it on the server with: "
                "sudo bash scripts/setup/strongbox.sh save <name> (what you type is not shown).")


class ErrorStrongbox(RuntimeError):
    """Strongbox without a key, wrong key, tampered file or invalid data."""


def generate_key() -> str:
    return base64.b64encode(secrets.token_bytes(32)).decode()


def _read_key(text: str) -> bytes:
    try:
        key = base64.b64decode((text or "").strip(), validate=True)
    except ValueError as exc:
        raise ErrorStrongbox("STRONGBOX_KEY is not valid base64.") from exc
    if len(key) != 32:
        raise ErrorStrongbox("STRONGBOX_KEY must be 32 bytes long (create it with scripts/setup/strongbox.sh init).")
    return key


def name_valid(name: str) -> str:
    n = (name or "").strip().lower()
    if not NAME_VALID.match(n):
        raise ErrorStrongbox('Invalid name: lower case, numbers, "-", "_" or ".", up to 40 characters.')
    return n


# ---------- sentences that look like a password (so they never reach the chat) ----------

def _flat(text: str) -> str:
    t = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


# "code" is not included: "my code is slow" is a normal sentence in the workshop.
_WORD = r"(password|passwd|passcode|pass|key|pin|access code)"
_OF_SOMETHING = r"\s+(for|of|to)\s+[^\s:=]+(\s+[^\s:=]+){0,2}?"
# "my key is X", "the router password is X", "the password for the router is X". "The key is that
# it works" is not a secret: with a bare "the key" something must say what it opens.
_SECRET_SAID = re.compile(
    rf"\b((my|your|our)\s+([\w-]+\s+){{0,2}}{_WORD}({_OF_SOMETHING})?"
    rf"|the\s+([\w-]+\s+){{1,2}}{_WORD}|(the\s+)?{_WORD}{_OF_SOMETHING})\s*(is|:|=)\s*(?!that\b)\S+")
_SAVES_SECRET = re.compile(
    rf"\b(save|store|note down|write down|note|remember|memori[sz]e)\s+(the|my|this|our)\s+([\w-]+\s+){{0,2}}{_WORD}\b"
    r".*\S\s*(:|=|\bis\b)\s*\S+")


def seems_secret(text: str) -> bool:
    """Does the message carry a password? Then it is not stored and does not go to the AI."""
    t = _flat(text)
    return bool(_SECRET_SAID.search(t) or _SAVES_SECRET.search(t))


# ---------- the strongbox ----------

class StrongboxStrong:
    def __init__(self, dir_data: Path, key_b64: str, zone: str = "Europe/Madrid", log=None):
        self.path = Path(dir_data) / FILE
        self._key_txt = (key_b64 or "").strip()
        self.zone = ZoneInfo(zone)
        self.log = log          # RegistroAcciones o None
        self._lock = threading.Lock()

    @property
    def configured(self) -> bool:
        return bool(self._key_txt)

    def _aes(self):
        if not self._key_txt:
            raise ErrorStrongbox("The strongbox has no key. On the server: sudo bash scripts/setup/strongbox.sh init "
                            "and restart White.")
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        return AESGCM(_read_key(self._key_txt))

    def _now(self) -> str:
        return datetime.now(self.zone).isoformat(timespec="seconds")

    def _load(self) -> dict:
        if not self.path.exists():
            return {"inputs": {}}
        raw = self.path.read_bytes()
        if not raw.startswith(HEADER):
            raise ErrorStrongbox("The strongbox file does not have the expected format.")
        nonce, encrypted = raw[len(HEADER):len(HEADER) + 12], raw[len(HEADER) + 12:]
        from cryptography.exceptions import InvalidTag
        try:
            flat = self._aes().decrypt(nonce, encrypted, HEADER)
        except InvalidTag as exc:
            raise ErrorStrongbox("I can't open the strongbox: the key is not the right one or the file was tampered with.") from exc
        return json.loads(flat.decode("utf-8"))

    def _write(self, data: dict) -> None:
        nonce = secrets.token_bytes(12)
        encrypted = self._aes().encrypt(nonce, json.dumps(data, ensure_ascii=False).encode("utf-8"), HEADER)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".strongbox-", dir=self.path.parent)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(HEADER + nonce + encrypted)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def _note(self, action: str, who: str, channel: str, params: dict, result: str, ok: bool = True) -> None:
        if self.log:
            self.log.note(action, who, channel, params, result, ok)

    # ---------- what may be seen (no secrets) ----------

    def listing(self) -> list[dict]:
        with self._lock:
            inputs = self._load()["inputs"]
        return [{"name": n, **{k: v for k, v in e.items() if k != "secret"}}
                for n, e in sorted(inputs.items())]

    def exists(self, name: str) -> bool:
        return any(e["name"] == name for e in self.listing())

    # ---------- changes ----------

    def save(self, name: str, secret: str, user: str = "", purpose: str = "",
                who: str = "user", channel: str = "shell") -> bool:
        """Saves or replaces. Returns True if it already existed."""
        name = name_valid(name)
        if not secret or len(secret) > MAX_SECRET:
            raise ErrorStrongbox("The secret is empty or too long.")
        with self._lock:
            data = self._load()
            previous = data["inputs"].get(name, {})
            now = self._now()
            data["inputs"][name] = {
                "secret": secret, "user": user.strip()[:120], "purpose": purpose.strip()[:200],
                "created": previous.get("created", now), "changed": now,
                "used": previous.get("used", ""), "usages": previous.get("usages", 0),
            }
            self._write(data)
        self._note("strongbox_save", who, channel, {"name": name, "user": user},
                     "reemplazada" if previous else "fresh")
        return bool(previous)

    def remove(self, name: str, who: str = "user", channel: str = "shell") -> bool:
        name = name_valid(name)
        with self._lock:
            data = self._load()
            if name not in data["inputs"]:
                return False
            del data["inputs"][name]
            self._write(data)
        self._note("strongbox_remove", who, channel, {"name": name}, "removed")
        return True

    def use(self, name: str, purpose: str, who: str = "white", channel: str = "system") -> tuple[str, str]:
        """(user, secret) for White's code. NEVER to return it to the chat."""
        name = name_valid(name)
        with self._lock:
            data = self._load()
            e = data["inputs"].get(name)
            if not e:
                self._note("strongbox_use", who, channel, {"name": name, "purpose": purpose}, "does not exist", ok=False)
                raise ErrorStrongbox(f"I don't have \"{name}\" in the strongbox. {HOW_SAVE.replace('<name>', name)}")
            e["used"], e["usages"] = self._now(), e.get("usages", 0) + 1
            self._write(data)
        self._note("strongbox_use", who, channel, {"name": name, "purpose": purpose}, "used")
        mask.record(e["secret"])  # from now on, if it slips into a log, it shows as ***
        return e.get("user", ""), e["secret"]


# ---------- command line (used by scripts/setup/strongbox.sh) ----------

def _since_environment():
    from .db import BaseData
    from .log import LogActions
    data = Path(os.environ.get("WHITE_DATA", "/data"))
    zone = os.environ.get("TZ", "Europe/Madrid")
    log = None
    if (data / "white.sqlite3").exists():
        log = LogActions(BaseData(data / "white.sqlite3"), data / "logs" / "actions.jsonl", zone)
    return StrongboxStrong(data, os.environ.get("STRONGBOX_KEY", ""), zone, log)


def main(args=None) -> int:
    p = argparse.ArgumentParser(prog="python -m white.strongbox", description="White's strongbox")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    g = sub.add_parser("save")
    g.add_argument("name")
    g.add_argument("--user", default="")
    g.add_argument("--purpose", default="")
    q = sub.add_parser("remove")
    q.add_argument("name")
    sub.add_parser("generate_key")
    a = p.parse_args(args)
    if a.command == "generate_key":
        print(generate_key())
        return 0
    strongbox = _since_environment()
    try:
        if a.command == "list":
            inputs = strongbox.listing()
            if not inputs:
                print("The strongbox is empty.")
            for e in inputs:
                print(f"- {e['name']}: user \"{e['user'] or '-'}\", for \"{e['purpose'] or '-'}\", "
                      f"changed {e['changed'][:16]}, used {e['usages']} time(s)")
        elif a.command == "save":
            secret = sys.stdin.read().rstrip("\r\n")
            existed = strongbox.save(a.name, secret, a.user, a.purpose, who="user", channel="shell")
            print(f"\"{name_valid(a.name)}\" {'replaced' if existed else 'saved'} "
                  f"({len(secret)} caracteres).")
        elif a.command == "remove":
            print("Removed." if strongbox.remove(a.name) else "It does not exist.")
    except ErrorStrongbox as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
