"""Offline encyclopedia: Wikipedia (a Kiwix ZIM file) to answer without spending on AI.

The file goes in /encyclopedia (read-only). Without it the tool says so and White goes on.
Nothing is written or sent outside.
"""

from __future__ import annotations

import html
import os
import re
from pathlib import Path

from .base import Result, tool

MAX_CHARS = 900
_opened_items: dict[str, object] = {}
FORUMS = {"electronics": "electronics", "arduino": "arduino", "robotica": "robotics"}


def _folder() -> Path:
    return Path(os.environ.get("WHITE_ENCYCLOPEDIA", "/encyclopedia"))


def _path(forum: str | None = None) -> Path | None:
    """Wikipedia (first .zim of the folder) or a technical forum (technical/ folder)."""
    if forum:
        f = _folder() / "technical" / f"{FORUMS.get(forum, forum)}.zim"
        return f if f.is_file() else None
    z = sorted(_folder().glob("*.zim")) if _folder().is_dir() else []
    return z[0] if z else None


def _open(forum: str | None = None):
    path = _path(forum)
    if path is None:
        return None
    if str(path) not in _opened_items:
        from libzim.reader import Archive   # late import: only if there is an encyclopedia
        _opened_items[str(path)] = Archive(str(path))
    return _opened_items[str(path)]


def _text_flat(content: bytes) -> str:
    t = content.decode("utf-8", "ignore")
    t = re.sub(r"(?is)<(script|style|table|sup)[^>]*>.*?</\1>", " ", t)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    return " ".join(html.unescape(t).split())


def clean_forum(t: str) -> str:
    """Removes from a Stack Exchange page the menus and dates at the top, and leaves the question."""
    stamp = "Users About Home Questions Tags Users About "
    if stamp in t:
        t = t.split(stamp, 1)[1]
    t = re.sub(r"^.*?Viewed [\d,.k]+ times\s*(\d+\s+)?", "", t, count=1) if "Viewed" in t[:300] else t
    return t.strip()


def _summary(z, e, forum: str | None = None) -> tuple[str, str] | None:
    if e.is_redirect:
        e = e.get_redirect_entry()
    t = _text_flat(bytes(e.get_item().content))
    if forum:
        t = clean_forum(t)
    elif t.startswith(e.title):   # the article repeats the title at the start
        t = t[len(e.title):].lstrip(" :")
        if t.startswith(e.title):
            t = t[len(e.title):].lstrip(" :")
    if len(t) > 80:
        return e.title, t[:MAX_CHARS].rsplit(" ", 1)[0] + "…"
    return None


def search(query: str, forum: str | None = None) -> tuple[str, str] | None:
    """(title, summary) of the best article for `query`: exact title, then titles, then full text."""
    z = _open(forum)
    if z is None:
        return None
    if forum:   # forums are searched by text: questions have no exact title
        from libzim.search import Query, Searcher
        for path in Searcher(z).search(Query().set_query(query)).getResults(0, 3):
            r = _summary(z, z.get_entry_by_path(path), forum)
            if r:
                return r
        return None
    for variante in (query, query.capitalize(), query.title()):
        try:
            r = _summary(z, z.get_entry_by_title(variante))
        except KeyError:
            continue
        if r:
            return r
    from libzim.search import Query, Searcher
    from libzim.suggestion import SuggestionSearcher
    for path in SuggestionSearcher(z).suggest(query).getResults(0, 3):
        try:
            r = _summary(z, z.get_entry_by_path(path))
        except KeyError:
            continue
        if r:
            return r
    for path in Searcher(z).search(Query().set_query(query)).getResults(0, 3):
        r = _summary(z, z.get_entry_by_path(path))
        if r:
            return r
    return None


@tool("encyclopedia",
             "Searches the Wikipedia (or technical forums about electronics, Arduino and robotics) stored at home (no internet, no AI spending) and gives the beginning of the article. "
             'Use it for "what is", "who was", general facts, science, history or geography.',
             parameters={"query": {"type": "string", "description": "Subject to look up"},
                         "forum": {"type": "string", "enum": list(FORUMS),
                                  "description": "Optional: technical forum (electronics, arduino, robotics) instead of Wikipedia"}},
             required=["query"])
def encyclopedia(ctx, params) -> Result:
    query = str(params.get("query", "")).strip()[:120]
    if not query:
        return Result("What do you want me to look up in the encyclopedia?", ok=False)
    forum = str(params.get("forum") or "").strip() or None
    if _path(forum) is None:
        return Result("That encyclopedia is not installed right now.", ok=False)
    try:
        r = search(query, forum)
    except Exception as e:
        return Result(f"The encyclopedia failed ({type(e).__name__}).", ok=False)
    if r is None:
        return Result(f'I did not find "{query}" in the encyclopedia.', ok=False)
    return Result(f"{r[0]}: {r[1]}", {"title": r[0]})
