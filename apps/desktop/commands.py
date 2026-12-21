"""What the desktop app decides by itself, without asking the brain.

- `filter_ear`: which of the things the microphone hears are meant for White (the word
  "White", or a conversation already open) and which are noise or Whisper hallucinations.
- `command_local`: orders about the app's own windows ("enlarge it", "close it", "move it to
  the other monitor") and opening the applications listed in desktop.ini.
- Two workshops ("open two workshops"), passing parts between them ("pass it to the other
  workshop") and merging them ("merge the workshops").
- `greeting`: "Hello, I'm White. Good morning, Sam, how are you?".

Everything here is pure (standard library only), so it can be tested anywhere.
Speaking another language? The regular expressions below are the only thing to translate.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime


def normalize(text: str) -> str:
    """Same as in the brain: lower case, no accents or punctuation, single spaces."""
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[¿?¡!.,;:«»\"'’()]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


# Sentences Whisper makes up out of silence or noise.
_HALLUCINATIONS = re.compile(
    r"amara\.?\s?org|subtitles by|subtitled by|transcribed by|thanks for watching|thank you for watching|"
    r"(please|don t forget to) subscribe|like and subscribe|"
    r"^(you|bye|thank you|thanks|music|applause|laughter|silence)$|^\W*$")

# How "White" may come out in the transcription.
_WHITE = re.compile(r"\b(white|whyte|wight|whites)\b")


def filter_ear(text: str, conversation_opened: bool) -> str | None:
    """Returns the order for White, or None if it is not meant for it.

    While the conversation is open (White has just spoken) any sentence counts; otherwise it
    has to be named. "White" on its own returns "white" (the app answers "Yes?").
    """
    t = normalize(text)
    if len(t) < 2 or _HALLUCINATIONS.search(t):
        return None
    if _WHITE.search(t):
        rest = _WHITE.sub(" ", t)
        rest = re.sub(r"^\s*(hey|hi|hello|ok|okay)\s+", " ", rest + " ")
        rest = re.sub(r"\s+", " ", rest).strip()
        return rest or "white"
    if conversation_opened:
        return t
    return None


def greeting(name: str, now: datetime | None = None) -> str:
    h = (now or datetime.now()).hour
    band = "Good morning" if 5 <= h < 12 else "Good afternoon" if 12 <= h < 18 else "Good evening"
    who = f", {name}" if name else ""
    return f"Hello, I'm White. {band}{who}, how are you?"


# What an order may point at: "it", "this tab", "the window", "the workshop"…
_OBJ = r"(?: (?:it|this|that)| (?:this|that|the|my) (?:current )?(?:tab|window|app|application|screen))"
_NAMED = r"(?: the \w+(?: 3d)?| the 3d \w+)"

_ENLARGE = re.compile(rf"^(?:enlarge|maximi[sz]e)(?:{_OBJ}|{_NAMED})?$|^make (?:it|this) (?:bigger|larger|big)$")
_FULL = re.compile(r"^(?:(?:go |make it |put it (?:in |on )?|in )?full ?screen)$")
_SHRINK = re.compile(rf"^(?:shrink|minimi[sz]e|hide)(?:{_OBJ}|{_NAMED})?$|^make (?:it|this) small(?:er)?$|"
                     r"^(?:get|move|take) (?:it|this) out of the way$")
_CLOSE = re.compile(rf"^close(?:{_OBJ}|{_NAMED})?$")
_MOVE = re.compile(r"^(?:take|move|put|send) (?:it|this|this window|the window) (?:to|on|onto) "
                   r"the (?:other|second) (?:monitor|screen|display)$")
_TWO_WORKSHOPS = re.compile(r"^(?:open|launch|start|show|give me|i want)(?: me| up)? (?:the )?(?:2|two) workshops\b")
_WORKSHOP_SIDE = re.compile(r"^(?:open|launch|start|put|show)(?: me| up)? (?:the |a |another )?(?:3d )?workshop "
                            r"(?:on|to|in) the (?P<side>left|right)(?: (?:hand )?(?:side|monitor|screen|display))?$")
_PASS_ON = re.compile(r"^(?:pass|take|send|move) (?:it|this|that|this part|that part|the part) (?:over )?to "
                      r"the (?:other|left|right)(?: hand)? workshop$")
_MERGE = re.compile(r"^(?:merge|join|combine) (?:(?:the|both|both the) )?(?:(?:2|two) )?workshops$|"
                    r"^(?:put|bring) everything (?:in|into|together in) (?:one|this|the same) workshop$")
_INSTALL_PC = re.compile(r"^(?:please )?(?:download and )?install (?:me )?(?:the )?(?:program |app |application )?"
                         r"(?P<x>[\w .+-]+?)(?: on (?:the |my |this )?(?:pc|computer|laptop))?$")
_UNINSTALL_PC = re.compile(r"^(?:please )?(?:uninstall|remove) (?:the )?(?:program |app |application )?"
                           r"(?P<x>[\w .+-]+?)(?: from (?:the |my |this )?(?:pc|computer|laptop))?$")
_OPEN = re.compile(r"^(?:open|launch|start|run)(?: me| up)?(?: the (?:app|application)(?: called)?)? (?P<x>.+)$")
_OTHER_MACHINE = re.compile(r"\b(?:on|in|to|from|at) ")


def name_app(text: str, applications: dict[str, str]) -> str | None:
    """Finds an application of desktop.ini by its name (no accents, no articles)."""
    x = normalize(text)
    x = re.sub(r"^(the|my) ", "", x)
    x = re.sub(r" (on|to) the (other|second) (monitor|screen|display)$", "", x)
    for name in applications:
        n = normalize(name)
        if x == n or re.sub(r"^the ", "", n) == x:
            return name
    return None


def program_to_install(text: str) -> str | None:
    """"install VLC on my PC" -> "vlc". If it names another machine, None: the brain handles it."""
    m = _INSTALL_PC.match(normalize(text))
    if not m or _OTHER_MACHINE.search(m["x"] + " "):
        return None
    return m["x"].strip()


def program_to_uninstall(text: str) -> str | None:
    """"uninstall VLC from the PC" -> "vlc". If it names another machine, None."""
    m = _UNINSTALL_PC.match(normalize(text))
    if not m or _OTHER_MACHINE.search(m["x"] + " "):
        return None
    return m["x"].strip()


def command_local(text: str, applications: dict[str, str]) -> dict | None:
    """If the order is about the app's windows, what to do; otherwise None (the brain decides)."""
    t = normalize(text)
    if _TWO_WORKSHOPS.match(t):
        return {"action": "two_workshops"}
    m = _WORKSHOP_SIDE.match(t)
    if m:
        return {"action": "launch", "window": {"view": "workshop", "title": "Workshop", "side": m["side"]}}
    for pattern, action in ((_PASS_ON, "pass_on"), (_MERGE, "merge"), (_ENLARGE, "enlarge"),
                            (_FULL, "screen_full"), (_SHRINK, "shrink"), (_MOVE, "move")):
        if pattern.match(t):
            return {"action": action}
    m = _OPEN.match(t)
    if m:
        app = name_app(m["x"], applications)
        if app:
            return {"action": "launch", "window": {"app": app, "monitor": "free"}}
    # "close the door" is for the house, not for the windows on the screen.
    if _CLOSE.match(t) and not re.search(r"\b(doors?|taps?|blinds?|shutters?|curtains?|garage|gate|valve)\b", t):
        return {"action": "close"}
    return None
