"""External accounts: reading mail and calendar, RSS news.

Read only. Credentials come from environment variables (never returned, never
logged); without them, the tool says what is missing. Banking is out of scope.
Network access is injected (`open`) so it can be tested.
"""

from __future__ import annotations

import json
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

# Environment variable -> what it is for. Only whether it is set is ever told, never its value.
ACCOUNTS = {
    "GOOGLE_ACCESS_TOKEN": "Gmail and Calendar (read-only token)",
    "ELEVENLABS_API_KEY": "ElevenLabs (voice; optional)",
    "RSS_FEEDS": "RSS news (comma-separated addresses)",
}


def inventory(env: dict) -> list[dict]:
    return [{"variable": k, "purpose": v, "configured": bool((env.get(k) or "").strip())}
            for k, v in ACCOUNTS.items()]


def _open(req, timeout=10):
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (fixed https addresses or the user's own feeds)
        return r.read()


def _google(path: str, token: str, launch) -> dict:
    req = urllib.request.Request("https://www.googleapis.com/" + path,
                                 headers={"Authorization": f"Bearer {token}"})
    return json.loads(launch(req))


def mails_no_seen_ids(token: str, maximum: int = 5, launch=_open) -> list[dict]:
    listing = _google(f"gmail/v1/users/me/messages?q=is:unread&maxResults={int(maximum)}", token, launch)
    output = []
    for m in listing.get("messages", []):
        d = _google(f"gmail/v1/users/me/messages/{m['id']}?format=metadata"
                    "&metadataHeaders=From&metadataHeaders=Subject", token, launch)
        cab = {h["name"]: h["value"] for h in d.get("payload", {}).get("headers", [])}
        output.append({"from": cab.get("From", "?"), "subject": cab.get("Subject", "(no subject)")})
    return output


def upcoming_events(token: str, maximum: int = 5, now: datetime | None = None, launch=_open) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    since = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    d = _google("calendar/v3/calendars/primary/events?singleEvents=true&orderBy=startTime"
                f"&maxResults={int(maximum)}&timeMin={since}", token, launch)
    return [{"title": e.get("summary", "(untitled)"),
             "at": e.get("start", {}).get("dateTime") or e.get("start", {}).get("date", "?")}
            for e in d.get("items", [])]


def news(feeds: list[str], by_feed: int = 3, launch=_open) -> list[dict]:
    output = []
    for url in feeds:
        if not url.startswith(("http://", "https://")):
            continue
        try:
            root = ET.fromstring(launch(urllib.request.Request(url)))
        except Exception:  # one broken feed does not take down the rest
            continue
        items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
        for it in items[:by_feed]:
            t = it.find("title")
            if t is None:
                t = it.find("{http://www.w3.org/2005/Atom}title")
            if t is not None and t.text:
                output.append({"source": url, "title": t.text.strip()})
    return output
