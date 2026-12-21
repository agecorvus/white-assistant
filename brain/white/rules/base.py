"""Shared pieces of the rules: types and text helpers."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Callable

_CONTRACTIONS = re.compile(r"\b(what|where|how|who|that|it|there|here)'s\b")


def normalize(text: str) -> str:
    """Lower case, no accents or punctuation, single spaces ("What's up?" -> "what is up")."""
    text = unicodedata.normalize("NFKD", text.lower().replace("\u2019", "'"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = _CONTRACTIONS.sub(r"\1 is", text).replace("'", "")
    text = re.sub(r"[?!.,;:\"]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


# "Hey White, could you please ..." changes nothing in the order.
_BEFORE = re.compile(r"^(?:(?:hey|ok|okay|hi) (?=white )|white |please |(?:can|could|would|will) you (?:please )?"
                     r"|i want you to |id like you to )+(?=\S)")
_AFTER = re.compile(r"(?<=\S)(?: please| white| for me| right now)+$")


def clean(text: str) -> str:
    """Normalized text without the wake word or the courtesy around the order."""
    return _AFTER.sub("", _BEFORE.sub("", normalize(text)))


@dataclass
class Context:
    """What a rule can use."""

    spending: object               # spending.SpendingControl
    treatment: str = "Boss"
    tone: str = "serious"
    white: object = None           # core.White
    who: str = "user"
    channel: str = "api"
    original: str = ""             # the text as written (accents, capitals), for the notes


@dataclass
class Answer:
    text: str
    rule: str
    tokens: int = 0                # always 0: that is why rules exist
    pending_items: list[int] = field(default_factory=list)
    data: dict = field(default_factory=dict)


@dataclass
class Rule:
    name: str
    pattern: re.Pattern
    action: Callable[[Context, re.Match], "str | Answer | None"]


def use(ctx: Context, tool: str, rule: str, params: dict | None = None) -> Answer:
    """Runs a tool and wraps its result as the answer of a rule."""
    res, pending_id = ctx.white.run(tool, params or {}, ctx.who, ctx.channel)
    return Answer(res.text, rule, pending_items=[pending_id] if pending_id else [], data=res.data)


def rule(name: str, pattern: str, action) -> Rule:
    """Rule whose action is a function, or the name of a tool that needs no parameters."""
    if isinstance(action, str):
        tool = action
        return Rule(name, re.compile(pattern), lambda ctx, _m: use(ctx, tool, name))
    return Rule(name, re.compile(pattern), action)


# Rules detect the order in the normalized text, but what gets saved comes from the
# original one, with its accents and capitals.
PREFIX = r"^\s*(?:(?:hey|ok|okay)\s+)?(?:white[\s,:]+)?(?:please[\s,]+)?(?:(?:can|could|would)\s+you\s+)?(?:please\s+)?"


def rest(original: str, pattern: str) -> str:
    """What follows `pattern` in the original text."""
    m = re.match(PREFIX + pattern, original, re.IGNORECASE)
    return original[m.end():].strip(" ,:.-") if m else ""


def without_prefix(original: str) -> str:
    return re.sub(PREFIX, "", original, count=1, flags=re.IGNORECASE)


def only_admin(ctx: Context, name: str) -> Answer | None:
    """The refusal if the user is not an administrator, or None if they may go on."""
    if ctx.white.role(ctx.who) != "admin":
        from ..profiles import NO_ALLOWED
        return Answer(NO_ALLOWED, name)
    return None
