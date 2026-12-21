"""Reach the brain from outside home through Cloudflare Access (optional).

1. `cloudflared access login <url_outside>` opens the browser on the Access page; you sign in
   (with a security key, if your policy asks for one). cloudflared keeps a short-lived JWT.
2. `cloudflared access token -app=<url_outside>` returns that JWT, and the local proxy sends it
   in the `cf-access-token` header of every request. White's token still travels separately.

It needs an Access application in your Cloudflare account. Until then, leave `url_outside` empty.
"""

from __future__ import annotations

import shutil
import subprocess
import urllib.request
from pathlib import Path


def cloudflared(joined_a: Path | None = None) -> str | None:
    """Path to cloudflared: the one on the USB stick if it is there, else the system's."""
    if joined_a:
        for name in ("cloudflared.exe", "cloudflared"):
            p = joined_a / name
            if p.is_file():
                return str(p)
    return shutil.which("cloudflared")


def answers(url: str, wait: float = 3) -> bool:
    """Does the brain answer at that address? (/health needs no token.)"""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/health", timeout=wait) as r:
            return r.status == 200
    except Exception:
        return False


def token_access(url: str, exe: str, enter: bool = True) -> str:
    """Access JWT for `url` ("" if there is none). With `enter`, opens the sign-in if needed."""
    def ask() -> str:
        r = subprocess.run([exe, "access", "token", f"-app={url}"], capture_output=True, text=True, timeout=30)
        t = (r.stdout or "").strip()
        return t if r.returncode == 0 and t.count(".") == 2 else ""
    t = ask()
    if not t and enter:
        print("Opening Cloudflare Access in the browser: sign in (and touch your security key)...")
        subprocess.run([exe, "access", "login", url], timeout=300)
        t = ask()
    return t
