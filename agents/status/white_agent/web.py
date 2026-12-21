"""Opens web pages and the workshop, only on the domains the configuration allows."""

from __future__ import annotations

import shutil
import subprocess
from urllib.parse import urlsplit

from .actions import HOST
from .config import listing


def domains(cfg: dict) -> list[str]:
    """DOMAINS=a.com,b.org: only pages of these domains (and their subdomains) are opened."""
    return [d.lower().lstrip(".") for d in listing(cfg.get("DOMAINS", "")) if HOST.match(d.strip().lstrip("."))]


def url_allowed(url: str, allowed: list[str]) -> str:
    """Empty if the URL is fine; otherwise, the reason. http/https, no credentials or line breaks."""
    if len(url) > 500 or any(c in url for c in "\r\n\x00 \t"):
        return "The URL must be a single line of up to 500 characters, without spaces"
    try:
        portions = urlsplit(url)
        host = (portions.hostname or "").lower()
    except ValueError:
        return "Invalid URL"
    if portions.scheme not in ("http", "https") or not host:
        return "Only http or https addresses are opened"
    if portions.username is not None or portions.password is not None or "@" in portions.netloc:
        return "The URL can't carry a username or a password"
    if not any(host == d or host.endswith("." + d) for d in allowed):
        return f"\"{host}\" is not in this machine's DOMAINS ({', '.join(allowed) or 'empty'})"
    return ""


def open_web(cfg: dict, action: str, url: str, trial: bool) -> tuple[bool, str]:
    """open_url / open_chrome / open_workshop with xdg-open (same as the Windows agent)."""
    if action == "open_workshop":
        url = (cfg.get("WORKSHOP_URL") or cfg.get("WHITE_URL", "http://192.168.1.10:8700")).strip().rstrip("/")
        reason = url_allowed(url, [(urlsplit(url).hostname or "").lower()])
        url += "/#workshop"
    else:
        reason = url_allowed(url, domains(cfg))
    if reason:
        return False, reason
    command = ["xdg-open", url]
    if action == "open_chrome":
        chrome = cfg.get("CHROME") or shutil.which("google-chrome") or shutil.which("chromium") or "google-chrome"
        command = [chrome, "--new-window", url]
    if trial:
        return True, "I would do: " + " ".join(command)
    try:
        subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as exc:
        return False, f"I couldn't open it: {exc}"
    return True, f"Opened: {url}"
