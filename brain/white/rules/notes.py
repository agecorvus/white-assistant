"""Memory: reminders, facts about the user, notes, diary, strongbox and files."""

from __future__ import annotations

import re

from .base import PREFIX, Answer, Context, rest, rule, use


def _remember(ctx: Context, _m) -> Answer:
    """"remember that ..." / "remember with permission that ...": saves a fact about the user."""
    permission = bool(re.search(r"with permission", ctx.original, re.IGNORECASE))
    text = rest(ctx.original, r"(?:remember|memorize)(?:\s+with\s+permission)?\s+that")
    if not text:
        return Answer("What do you want me to remember?", "remember_fact")
    return use(ctx, "remember", "remember_fact", {"text": text, "permission": permission})


def _forget_fact(ctx: Context, m) -> Answer:
    """"forget that" (the last fact), "forget the one about Ana" or "forget that ..."."""
    what = (m["q"] or m["q2"] or "").strip()
    return use(ctx, "forget_fact", "forget_fact", {"what": what})


def _jot(ctx: Context, _m) -> Answer:
    text = rest(ctx.original, r"(?:(?:write|jot|note)\s+(?:this\s+|that\s+)?down|make\s+a\s+note|take\s+a\s+note|"
                              r"note)(?:\s+(?:this|that|of))?\s*[:,]?")
    if not text:
        return Answer("What do you want me to note?", "jot")
    return use(ctx, "jot_note", "jot", {"text": text})


def _diary(ctx: Context, _m) -> Answer:
    m = re.match(PREFIX + r"diary(?:\s+(?:of|for))?(?:\s+the)?\s+(?P<p>[^:]{1,60}):\s*(?P<t>.+)$",
                 ctx.original, re.IGNORECASE | re.DOTALL)
    if not m:
        return Answer("Say it like this: \"diary greenhouse: I finished the tests\".", "daily")
    return use(ctx, "note_daily", "daily", {"project": m["p"].strip(), "text": m["t"].strip()})


def _save_in_strongbox(_ctx: Context, _m) -> str:
    from ..strongbox import HOW_SAVE
    return HOW_SAVE


REMINDERS = [
    rule("remember", r"^(remind me|wake me|let me know|alert me|set (a reminder|an alarm)|dont let me forget|remember to)\b",
         lambda ctx, _m: use(ctx, "create_reminder", "remember", {"phrase": ctx.original})),
    rule("list_reminders", r"^(what|which|list|show me|list me|my|tell me)?( the| my)? ?reminders"
                           r"( do i have| are there| pending)*$", "list_reminders"),
    rule("remove_reminder", r"^(remove|cancel|delete|complete|done)( the)? reminder (no |number )?(?P<n>\d+)$",
         lambda ctx, m: use(ctx, "remove_reminder", "remove_reminder", {"id": int(m["n"])})),
]

FACTS = [
    rule("strongbox", r"^what (is|do you (have|keep)) in (the|your) strongbox$|^(show me |open )?(the|your) strongbox$"
                      r"|^what (passwords|credentials|keys) do you (have|keep)$", "strongbox"),
    rule("remember_fact", r"^(remember|memorize)( with permission)? that\b", _remember),
]

NOTES = [
    rule("known_facts", r"^(what|how much) do you know about me$", "known_facts"),
    rule("forget_fact", r"^forget (this|that|it)$|^forget (?P<q>that .+)$"
                        r"|^forget (the (one|fact)|what i said|what you know) about (?P<q2>.+)$",
         lambda ctx, m: _forget_fact(ctx, m)),
    rule("save_in_strongbox", r"^(save|write down|note|memorize|store) (the|my|a|this) (\w+ )?(password|passcode|key|credential)\b",
         _save_in_strongbox),
    rule("jot", r"^((write|jot|note) (this |that )?down|(make|take) a note|note)\b", _jot),
    rule("daily", r"^diary\b", _diary),
    rule("where", r"\bwhere (did i (leave|left) off|was i|am i)( with| on| in)? (the |my )?(?P<p>.+)$",
         lambda ctx, m: use(ctx, "where_was_i", "where", {"project": m["p"]})),
    rule("search", r"^(search|look in|find in)( in)?( my)? notes (for |about )?(?P<q>.+)$"
                   r"|^what (do i have|did i) (noted|note|write|written)( down)? (about|on) (?P<q2>.+)$",
         lambda ctx, m: use(ctx, "search_notes", "search", {"query": m["q"] or m["q2"]})),
]

WEEKLY = [
    rule("weekly_summary", r"\b(write|make|do)( me)?( the| a)? weekly summary\b", "weekly_summary"),
]

FILES = [
    # "report.txt" arrives normalized as "report txt": the extension is joined again.
    rule("move_file", r"^move( the)?( file| folder)? (?P<o>[^ ]+)( (?P<e>[a-z0-9]{2,4}))? to( the)?( folder| directory)? "
                      r"(?P<d>[^ ]+)( folder| directory)?$",
         lambda ctx, m: use(ctx, "move_file", "move_file",
                            {"origin": m["o"] + ("." + m["e"] if m["e"] else ""), "target": m["d"]})),
    rule("list_files", r"^(what files do i have|(list|show)( me)?( my)? files|what is in my files)$",
         lambda ctx, _m: use(ctx, "list_files", "list_files", {})),
]
