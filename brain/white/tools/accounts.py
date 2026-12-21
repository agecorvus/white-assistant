"""Account tools: read-only, nothing is touched.

`connected_accounts`, `read_mail`, `read_calendar`, `read_news`. None of them returns
credentials. Without credentials they say what is missing (`missing`).
"""

from __future__ import annotations

import os

from .. import accounts as c
from ..gaps import missing
from .base import Result, tool


def _env(ctx) -> dict:
    return getattr(ctx, "env_accounts", None) or os.environ


def _open(ctx):
    return getattr(ctx, "open_accounts", None) or c._open


@tool("connected_accounts", "Says which external accounts (mail, calendar, news, voice) are configured. Never shows keys.")
def connected_accounts(ctx, params) -> Result:
    inv = c.inventory(_env(ctx))
    txt = "; ".join(f"{i['purpose']}: {'yes' if i['configured'] else 'no'}" for i in inv)
    return Result(txt, {"accounts": inv})


@tool("read_mail", "Reads (only subject and sender) the latest unread Gmail messages. It never sends or deletes anything.",
             parameters={"maximum": {"type": "integer", "description": "How many, 5 by default (10 at most)"}})
def read_mail(ctx, params) -> Result:
    tok = (_env(ctx).get("GOOGLE_ACCESS_TOKEN") or "").strip()
    if not tok:
        return missing("I can't read the mail", "configuration",
                     "set GOOGLE_ACCESS_TOKEN (gmail.readonly permission) in the server's .env and restart White")
    try:
        listing = c.mails_no_seen_ids(tok, min(int(params.get("maximum") or 5), 10), _open(ctx))
    except Exception:
        return Result("I could not check Gmail (expired token?).", ok=False)
    if not listing:
        return Result("You have no unread mail.", {"mails": []})
    return Result("Unread: " + "; ".join(f"{m['subject']} (from {m['from']})" for m in listing), {"mails": listing})


@tool("read_calendar", "Says the next events of the Google calendar. Read-only.",
             parameters={"maximum": {"type": "integer", "description": "How many, 5 by default (10 at most)"}})
def read_calendar(ctx, params) -> Result:
    tok = (_env(ctx).get("GOOGLE_ACCESS_TOKEN") or "").strip()
    if not tok:
        return missing("I can't see the calendar", "configuration",
                     "set GOOGLE_ACCESS_TOKEN (calendar.readonly permission) in the server's .env and restart White")
    try:
        ev = c.upcoming_events(tok, min(int(params.get("maximum") or 5), 10), launch=_open(ctx))
    except Exception:
        return Result("I could not check the calendar (expired token?).", ok=False)
    if not ev:
        return Result("There are no upcoming events.", {"events": []})
    return Result("Next: " + "; ".join(f"{e['title']} ({e['at']})" for e in ev), {"events": ev})


@tool("read_news", "Headlines of the RSS feeds the user configured.")
def read_news(ctx, params) -> Result:
    feeds = [f.strip() for f in (_env(ctx).get("RSS_FEEDS") or "").split(",") if f.strip()]
    if not feeds:
        return missing("I have no news feeds", "datum",
                     "set RSS_FEEDS=url1,url2 in the server's .env and restart White")
    n = c.news(feeds, launch=_open(ctx))
    if not n:
        return Result("The feeds gave no headlines right now.", {"news": []}, ok=False)
    return Result("Titulares: " + "; ".join(x["title"] for x in n), {"news": n})
