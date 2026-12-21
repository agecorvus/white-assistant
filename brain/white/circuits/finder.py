"""Search for parts in the catalogue, without AI.

- `by_name("add an SG90 servo")` -> "servo". Looks at the identifier, name and
  aliases; the longest match wins. Zero tokens.
- `by_function("something to measure distance", voltage=3.3)` -> candidates sorted
  by words in common with their function, category and aliases.
- `summary()` -> the minimum about each part (identifier, name, function and
  voltage) to hand to Claude when the AI-free search is not enough. Claude only
  returns identifiers, never data sheets.
- `compatibility(kind, boards)` -> whether a part suits the voltage of the boards
  already in the build.
"""

from __future__ import annotations

import re
import unicodedata

from .catalog import MODELS, Model

# Words that do not help to tell parts apart.
EMPTY = {
    "a", "an", "the", "to", "of", "for", "with", "in", "on", "at", "by", "from", "and", "or", "that", "which",
    "is", "it", "its", "my", "me", "i", "some", "something", "part", "need", "want", "give", "get", "find",
    "search", "look", "put", "add", "place", "use", "work", "works", "can", "v", "volts", "sensor", "module",
    "small", "whether", "there", "someone", "measure", "measures", "detect", "detects", "know", "read", "reads", "white", "what", "one",
}

# Roots that mean the same (all lowercase, without accents).
SYNONYMS = {word: root for root, words in {
    "distance": "distance obstacle obstacles far ultrasound ultrasonic",
    "motion": "motion presence people person movement",
    "temperature": "temperature heat cold degrees hot",
    "humidity": "humidity humid",
    "liquid": "water liquid liquids",
    "watering": "watering irrigation plant plants soil pot",
    "light": "light lights lighting darkness dark night day",
    "screen": "screen display show text",
    "sound": "sound beep alarm beeps buzz noise",
    "motor": "motor spin spins move moves wheels rotate",
    "angle": "angle arm",
    "button": "button press push",
    "wireless": "bluetooth radio wireless",
    "mains": "relay mains 230 socket lamp",
    "color": "colour colours color colors rgb",
    "tilt": "tilt accelerometer turn knock knocks rotation",
    "pressure": "pressure altitude",
    "adjust": "adjust regulate knob",
}.items() for word in words.split()}


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace(",", ".")  # "3,3 V" -> "3.3 v"
    text = re.sub(r"[^a-z0-9. ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _words(text: str) -> set[str]:
    output = set()
    for p in normalize(text).split():
        p = p.strip(".")
        if p and p not in EMPTY:
            output.add(SYNONYMS.get(p, p))
    return output


def _start(text: str, n: int = 3) -> set[str]:
    """The first `n` meaningful words (the verb and its object)."""
    output = []
    for p in normalize(text).split():
        p = p.strip(".,")
        if p and p not in EMPTY:
            output.append(SYNONYMS.get(p, p))
    return set(output[:n])


def _names(m: Model) -> list[str]:
    return [normalize(n) for n in (m.kind.replace("_", " "), m.kind, m.name, *m.alias) if n]


def by_name(text: str) -> str | None:
    """Identifier of the part named in the text, or None."""
    t = f" {normalize(text)} "
    best, length = None, 0
    for m in MODELS.values():
        for n in _names(m):
            if len(n) > length and f" {n} " in t:
                best, length = m.kind, len(n)
    return best


def voltage_requested(text: str) -> float | None:
    """"that works at 3.3 V" -> 3.3; "at 5 volts" -> 5.0."""
    m = re.search(r"\b(3\.3|3v3|5)\s*(v|volts?)\b", normalize(text))
    if not m:
        return None
    return 3.3 if m.group(1) in ("3.3", "3v3") else 5.0


def by_function(text: str, voltage: float | None = None, maximum: int = 3) -> list[dict]:
    """Parts that match what is needed, from most to least likely."""
    searched = _words(text) - {"3.3", "5", "volts"}
    literal = set(normalize(text).split()) - EMPTY
    voltage = voltage if voltage is not None else voltage_requested(text)
    candidates = []
    for m in MODELS.values():
        if m.category == "board" and "board" not in searched:
            continue
        own_ones = _words(" ".join((m.function, m.category, m.name, *m.alias)))
        points = len(searched & own_ones)
        if not points:
            continue
        # Tie-break: a match at the start of the function ("measure distance...") weighs more than a
        # passing one.
        if searched & _start(m.function):
            points += 0.5
        # The very word that was said beats a synonym ("distance" before "obstacle").
        if literal & set(normalize(m.function).split()):
            points += 0.25
        if voltage and m.voltage and voltage not in m.voltage:
            continue  # asks for 3.3 V and the part only works at 5 V (or the other way round)
        candidates.append((points, m.verified, m))
    candidates.sort(key=lambda c: (-c[0], not c[1], c[2].name))
    return [sheet_short(m) for _, _, m in candidates[:maximum]]


def sheet_short(m: Model) -> dict:
    return {"kind": m.kind, "name": m.name, "function": m.function,
            "voltage": list(m.voltage), "verified": m.verified}


def summary(category: str = "") -> list[dict]:
    """What Claude needs to choose: identifier, name, function and voltage."""
    return [sheet_short(m) for m in MODELS.values() if not category or m.category == category]


def compatibility(kind: str, boards: list[str]) -> list[str]:
    """Voltage warnings of part `kind` against the boards of the build."""
    m = MODELS[kind]
    alerts = []
    if not m.verified:
        alerts.append(f'{m.name} is "unverified": check its data sheet before building with it.')
    for t in dict.fromkeys(boards):
        board = MODELS.get(t)
        if not board or not board.logic or not m.voltage or m.category == "board":
            continue
        if board.logic not in m.voltage:
            alerts.append(f"{m.name} works at {' or '.join(f'{v:g}' for v in m.voltage)} V and "
                          f"{board.name} at {board.logic:g} V: check power supply and levels.")
    return alerts
