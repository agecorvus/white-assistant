"""Understands reminder sentences, without AI.

"remind me to buy milk tomorrow at 9" -> what to remind and when. The storage and
the triggers live in reminders.py.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta

MAX_TEXT = 300
HOUR_BY_DEFAULT = 9     # "tomorrow" without a time

_NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10,
            "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "half an": 0.5}

# Words that do not help to recognise a context.
_EMPTY = set("""the a an of to in on at with by for from my your me you it its this that these those and or
i we am is are be again time next when up into about some any""".split())
_VERBS = set("""open opens opening load loads loading enter enters go goes going use uses using look looks looking
talk talks talking put puts work works working return returns come comes coming ask asks say says touch touches
do does doing have has get gets arrive arrives see sees start starts starting build builds building connect
connects turn turns boot boots wake wakes back""".split())
_TURN_ON = re.compile(r"\b(turn(s|ed)? on|switch(es|ed)? on|power(s|ed)? on|start(s|ed)?( up)?|boots?|wakes?( up)?|"
                      r"comes? (on|back)|connects?|is on)\b|\b(turn|switch|power)\b.*\bon\b")

_PREFIX = re.compile(
    r"^\s*(?:hey\s+)?(?:white[\s,]+)?(?:please\s+)?(?:remind\s+me|set\s+(?:me\s+)?a\s+reminder|alert\s+me|let\s+me\s+know)"
    r"[\s,:]+(?:that\s+|to\s+|about\s+)?", re.IGNORECASE)
_CONTEXT = re.compile(r"[\s,]+(?:when(?:ever)?|next\s+time)\s+(?P<c>.+?)[\s.!]*$", re.IGNORECASE)
_WHEN = re.compile(
    r"(?:^|[\s,]+)(?P<t>"
    r"in\s+(?P<n>\d+|half\s+an|an?|one|two|three|four|five|ten|fifteen|twenty|thirty|forty)"
    r"\s+(?P<u>minutes?|mins?|hours?)"
    r"|(?:(?P<day>today|(?:the\s+)?day\s+after\s+tomorrow|tomorrow)\s+)?at\s+(?P<h>\d{1,2})(?:[:.](?P<m>\d{2}))?"
    r"(?:\s*(?P<ampm>[ap]\.?m\b\.?))?(?:\s+(?:in\s+the|at)\s+(?P<band>morning|afternoon|evening|night))?"
    r"(?:\s+(?P<after>today|(?:the\s+)?day\s+after\s+tomorrow|tomorrow))?"
    r"|(?P<only>(?:the\s+)?day\s+after\s+tomorrow|tomorrow))(?=[\s,.!]|$)", re.IGNORECASE)


class ErrorReminder(ValueError):
    """A sentence that is not understood, or a reminder that does not exist."""


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower().replace("_", " "))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", text)).strip()


def words_key(context: str) -> list[str]:
    """"I open the Arduino project" -> ["arduino", "project"]."""
    return [p for p in normalize(context).split() if p not in _EMPTY and p not in _VERBS]


def fits(word: str, tokens: set[str]) -> bool:
    """"project" matches "projects" and the other way round; short words, exactly."""
    if word in tokens:
        return True
    if len(word) < 4:
        return False
    return any(len(t) >= 4 and (t.startswith(word) or word.startswith(t)) for t in tokens)


def interpret(phrase: str, now: datetime, machines: dict | None = None) -> dict:
    """Sentence -> {text, kind (hour|context|machine), at, context, words, machine}."""
    rest = _PREFIX.sub("", phrase.strip(), count=1)
    data = {"kind": "", "at": "", "context": "", "words": [], "machine": ""}

    m = _CONTEXT.search(rest)
    if m:
        rest = rest[:m.start()]
        data.update(_interpret_context(m["c"].strip(), machines or {}))
    else:
        m = _WHEN.search(rest)
        if not m:
            raise ErrorReminder('Tell me when: "in 20 minutes", "tomorrow at 9", "at 6 in the afternoon" '
                                'or "when I open the Arduino project".')
        rest = (rest[:m.start()] + " " + rest[m.end():]).strip()
        data.update(kind="hour", at=_compute_hour(m, now).isoformat(timespec="seconds"))

    text = re.sub(r"^\s*(?:that|to|about)\s+", "", rest, flags=re.IGNORECASE).strip(" ,.;:")
    if not text:
        raise ErrorReminder('What should I remind you of? For example: "remind me to buy resistors tomorrow".')
    data["text"] = re.sub(r"\s+", " ", text)[:MAX_TEXT]
    return data


def _interpret_context(context: str, machines: dict) -> dict:
    norm = normalize(context)
    machine = next((n for n in machines if re.search(rf"\b{re.escape(normalize(n))}\b", norm)), "")
    if machine and _TURN_ON.search(norm):
        return {"kind": "machine", "machine": machine, "context": context}
    words = words_key(context)
    if not words:
        raise ErrorReminder(f'I cannot recognise "{context}". Say it with a more specific word.')
    return {"kind": "context", "words": words, "context": context}


def _compute_hour(m: re.Match, now: datetime) -> datetime:
    if m["u"]:
        word = re.sub(r"\s+", " ", m["n"].lower())
        n = _NUMBERS[word] if word in _NUMBERS else int(word)
        hours = m["u"].lower().startswith("h")
        return now + (timedelta(hours=n) if hours else timedelta(minutes=n))
    day_txt = normalize(m["day"] or m["after"] or m["only"] or "")
    days = 2 if "after" in day_txt else 1 if day_txt == "tomorrow" else 0
    half = ""   # "am" or "pm", if it was said
    if m["only"]:
        hour, minute = HOUR_BY_DEFAULT, 0
    else:
        hour, minute = int(m["h"]), int(m["m"] or 0)
        half = (m["ampm"] or "").lower().replace(".", "")
        if not half and m["band"]:
            half = "am" if m["band"].lower() == "morning" else "pm"
        if hour > 23 or minute > 59 or (m["ampm"] and not 1 <= hour <= 12):
            raise ErrorReminder(f"That time does not exist: {m['h']}:{m['m'] or '00'}")
        if half == "pm" and hour < 12:
            hour += 12
        elif half == "am" and hour == 12:
            hour = 0
    target = (now + timedelta(days=days)).replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now and not days:
        # "at 9" when it is already 10: tonight if am/pm was not said; otherwise tomorrow.
        if hour < 12 and not half and target.replace(hour=hour + 12) > now:
            target = target.replace(hour=hour + 12)
        else:
            target += timedelta(days=1)
    return target
