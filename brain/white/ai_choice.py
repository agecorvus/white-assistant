"""Which AI answers each question (to spend less).

Three Claude levels, from cheapest to dearest:

| Level     | Model               | Price (input / output, $ per million)   |
|-----------|---------------------|-----------------------------------------|
| quick     | claude-haiku-5-5    | 0.10 / 0.50  (about 40 times cheaper)   |
| medium    | claude-sonnet-5-5   | 2 / 10                                  |
| powerful  | claude-opus-5-5     | 4 / 20                                  |

How it is chosen, strongest first:
1. What you ask for in the message itself: "with opus: ...", "use the quick one,
   ...", "think hard: ..." (powerful). The prefix is removed before processing.
2. The selector in the panel chat (field `ai` of POST /api/message).
3. The panel's default mode, in Settings (`AI_MODE` in .env): `auto` or a fixed
   level.
4. In `auto`, without AI and for free: quick for everyday things and medium if the
   question looks hard (programming, designing, registering a new part...;
   "explain", "compare" or "why" only if it is not a short sentence) or is long.
   Powerful only when you ask for it.

The family (profiles.py) cannot ask for the powerful one: it stays on auto.

Gemini (optional, with GEMINI_API_KEY): level "gemini", the cheap option for small
talk. It only answers questions that touch nothing in the house (no tools, see
savings.py); in `auto` it replaces Haiku on those questions, and a better Gemini
(GEMINI_MODEL_GOOD, Flash) replaces Sonnet on the hard ones that do not touch the
house either. If it fails, its budget runs out or a tool is needed, Claude answers
with the chosen level. The orchestrator makes that switch, because it is the one
that knows whether tools are needed.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

LEVELS = ("quick", "medium", "powerful")
MODES = ("auto", "gemini") + LEVELS
MODELS = {"quick": "claude-haiku-5-5", "medium": "claude-sonnet-5-5", "powerful": "claude-opus-5-5"}
NAMES = {"quick": "Haiku (quick)", "medium": "Sonnet (medium)", "powerful": "Opus (powerful)",
           "gemini": "Gemini (the cheapest)"}

# Words that give away a hard question (compared in lower case). The "strong" ones (programming,
# designing, datasheets, registering parts...) are enough on their own. The "soft" ones ("why",
# "explain", "compare"...) also show up in short small talk ("why don't you use tokens?"): they only
# count if the question has some length (SHORT), to avoid paying Sonnet for one sentence.
_HARD = re.compile(
    r"\b(design\w*|program(?:me|ming)?|code|coding|debug\w*|optimi[sz]e\w*|plan (?:for|out|the|a)|"
    r"pinout|data ?sheet|register (?:a|the|this) (?:new )?part|add (?:a|the|this) (?:new )?part|"
    r"not in the catalogue?|new part|diagnos\w*|why does .* fail|what is wrong with)\b")
_HARD_SOFT = re.compile(
    r"\b(explain\w*|why|compar\w*|analy[sz]e\w*|calculat\w*|reason\w*|investigat\w*|"
    r"write (?:me )?an?|draft\w*|summari[sz]e\w*|translat\w*)\b")
SHORT = 50   # characters: below this, "why" or "explain" are not enough for medium
LONG = 280  # characters: a question this long usually carries context to think about

_LEVEL_REQUESTED = {
    "gemini": "gemini",
    "haiku": "quick", "quick": "quick", "fast": "quick", "cheap": "quick", "simple": "quick",
    "sonnet": "medium", "medium": "medium", "normal": "medium",
    "opus": "powerful", "powerful": "powerful", "smart": "powerful", "good": "powerful", "best": "powerful",
}
_PREFIX = re.compile(
    r"^(?:white[,:]?\s+)?(?:"
    r"(?:with|use|using|ask)\s+(?:the\s+)?(?P<n>" + "|".join(_LEVEL_REQUESTED) + r")\b(?:\s+(?:one|ai|model))?"
    r"|(?P<p>think\s+(?:hard|carefully|it\s+through)))"
    r"\s*[,:.\-]?\s*", re.IGNORECASE)


def _flat(text: str) -> str:
    """Lower case and without accents, keeping the length."""
    t = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


@dataclass
class Choice:
    level: str        # quick | medium | powerful | gemini
    model: str
    reason: str       # why (asked in the message, selector, setting, auto...)

    @property
    def name(self) -> str:
        return NAMES[self.level]


def remove_prefix(text: str) -> tuple[str, str | None]:
    """"with opus: what is ZFS?" -> ("what is ZFS?", "powerful"). Without a prefix, (text, None)."""
    m = _PREFIX.match(_flat(text.strip()))
    if not m:
        return text, None
    level = "powerful" if m.group("p") else _LEVEL_REQUESTED[m.group("n").lower()]
    rest = text.strip()[m.end():].strip()
    return (rest or text), level


def is_hard(text: str) -> bool:
    flat = _flat(text)
    if len(text) >= LONG or _HARD.search(flat):
        return True
    return len(text) >= SHORT and bool(_HARD_SOFT.search(flat))


def choose(text: str, mode: str = "auto", requested: str | None = None,
           in_message: str | None = None, role: str = "admin",
           model_powerful: str = MODELS["powerful"]) -> Choice:
    """Decides the level. `in_message` comes from remove_prefix; `requested`, from the panel selector.
    `model_powerful` is CLAUDE_MODEL from .env (Opus by default)."""
    models = {**MODELS, "powerful": model_powerful or MODELS["powerful"]}
    if requested == "auto":
        mode = "auto"  # "Auto" chosen by hand in the chat wins over the setting
    for origin, value in (("asked in the message", in_message), ("chosen in the chat", requested),
                          ("panel setting", mode)):
        if value == "gemini":
            return Choice("gemini", "", origin)  # the orchestrator sets the model (GEMINI_MODEL)
        if value in LEVELS:
            if value == "powerful" and role != "admin":
                break  # the family does not spend on the dear one: auto decides
            return Choice(value, models[value], origin)
    level = "medium" if is_hard(text) else "quick"
    return Choice(level, models[level], "auto: " + ("hard" if level == "medium" else "simple"))
