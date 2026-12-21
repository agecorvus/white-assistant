"""Portable White: everything on a USB stick, nothing installed on the computer you plug it into.

- The brain's token is stored **encrypted on the stick** (`data/token.encrypted`) with your
  White password: scrypt (random salt, n=2^15) derives the key and Fernet (AES-128-CBC +
  HMAC-SHA256) encrypts. Without the password the stick is useless.
- The password is typed when White.bat opens and is not stored anywhere.
- The settings and the WebView data stay on the stick too (`data/`).

Outside home the LAN address doesn't answer: then `url_outside` from desktop.ini is used
(Cloudflare Access, see access.py).
"""

from __future__ import annotations

import base64
import getpass
import hashlib
import json
import os
import secrets
from pathlib import Path

N_SCRYPT = 2 ** 15


def root() -> Path | None:
    """The stick's folder (White.bat sets WHITE_USB), or None if this isn't the portable version."""
    r = os.environ.get("WHITE_USB", "").strip()
    return Path(r) if r else None


def file() -> Path:
    return (root() or Path(".")) / "data" / "token.encrypted"


def _key(password: str, sal: bytes, n: int) -> bytes:
    k = hashlib.scrypt(password.encode("utf-8"), salt=sal, n=n, r=8, p=1, maxmem=128 * 1024 * 1024, dklen=32)
    return base64.urlsafe_b64encode(k)


def encrypt(token: str, password: str, n: int = N_SCRYPT) -> dict:
    from cryptography.fernet import Fernet
    sal = secrets.token_bytes(16)
    data = Fernet(_key(password, sal, n)).encrypt(token.encode("utf-8"))
    return {"v": 1, "n": n, "sal": base64.b64encode(sal).decode(), "data": data.decode()}


def decrypt(strongbox: dict, password: str) -> str | None:
    """The token, or None if the password is wrong."""
    from cryptography.fernet import Fernet, InvalidToken
    try:
        sal = base64.b64decode(strongbox["sal"])
        return Fernet(_key(password, sal, int(strongbox.get("n", N_SCRYPT)))).decrypt(strongbox["data"].encode()).decode()
    except (InvalidToken, KeyError, ValueError):
        return None


def prepare_interactive() -> bool:
    """First time: asks for the token (shown) and the White password (twice, hidden)."""
    print("Portable White: first time on this stick.")
    print("Paste White's token (the WHITE_TOKEN of your .env) and press Enter:")
    token = input("Token: ").strip()
    if len(token) < 16 or any(c.isspace() for c in token):
        print(f"That doesn't look like the token ({len(token)} characters). Nothing saved.")
        return False
    while True:
        c1 = getpass.getpass("White password (hidden as you type; at least 10): ")
        if len(c1) < 10:
            print("Too short.")
            continue
        if getpass.getpass("Again: ") != c1:
            print("They don't match.")
            continue
        break
    f = file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(encrypt(token, c1)), encoding="utf-8")
    print(f"Token saved encrypted in {f}. It can't be read without the password.")
    return True


def open_interactive(attempts: int = 3) -> str:
    """Asks for the password and returns the token ("" if it fails)."""
    strongbox = json.loads(file().read_text(encoding="utf-8"))
    for i in range(attempts):
        t = decrypt(strongbox, getpass.getpass("White password: "))
        if t:
            return t
        print("That's not it." + (" Try again." if i < attempts - 1 else ""))
    return ""
