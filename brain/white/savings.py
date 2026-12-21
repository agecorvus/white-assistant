"""Token savings: when Claude needs to receive the list of tools.

The tool list is about 6,000 of the ~7,800 tokens of each call. A general
knowledge question, small talk or "explain what a snapshot is" does not need it:
without it the call costs about 6 times less. It is only sent if the message
mentions something around the house (machines, workshop, notes, reminders...) or a
task is being resumed. When in doubt, it is sent (better to spend a little than to
fail).
"""

from __future__ import annotations

import re

from .rules import normalize

# Words that give away that something has to be looked at or touched (stems).
_OF_THE_HOME = re.compile(
    r"\b(?:("
    # machines, network and agents
    r"machine|truenas|pihole|minipc|mini pc|computer|server|service|container|docker|"
    r"disks?|drive|pool|snapshot of|copy|backup|network|wifi|router|device|agent|terminal|"
    r"temperature of|cpu|ram|memory of|update|restart|reboot|suspend|"
    r"bots?|trading|alerts?|tasks?|"
    # workshop and projects
    r"workshop|arduino|esp32|sensor|resistor|servo|motor|breadboard|wire|wiring|"
    r"circuit|assembl|build|robot|drone|projects?|code for|program for|simulat|"
    # memory, notes and diary
    r"notes?|vault|obsidian|write down|search|weekly summary|remember|remind|"
    r"calendar|agenda|e-?mail|"
    # White itself
    r"spending|budget|settings|configure|strongbox|resume|remove|delete|"
    r"history|conversation|what day|screen|"
    # alarms, alerts and times ("wake me up at 7", "in 10 minutes")
    r"alarm|wake|schedule|timer|stopwatch|tomorrow|tonight|this afternoon|this evening"
    r")\w*"
    # Short words that only count whole ("app" is not "apply", "car" is not "carefully").
    r"|(?:nas|pc|app|apps|ip|ips|turn|switch|shut|start|stop|log|logs|part|parts|nano|uno|leds?|car|pins?|"
    r"save|do it|make|put|set|open|show|time|date)\b)",
)
# A bare time ("7:15", "at 8", "in 10 minutes") is an order even if it does not say what.
_HOUR = re.compile(r"\b\d{1,2}:\d{2}\b|\bat \d|\bin \d+ (?:min|hour|sec)")


def is_followup(text: str, prior: str = "") -> bool:
    """True if it is a short sentence answering what White just asked or offered
    ("Tomorrow at 7:15", "yes, that one", "the second"). Without tools the cheap AI
    makes up that it did it, so these sentences always go with tools."""
    if not prior or len(text.split()) > 6:
        return False
    return "?" in prior[-200:] or bool(_OF_THE_HOME.search(normalize(prior)))


def needs_tools(text: str, resume: bool = False, prior: str = "") -> bool:
    """True if the message may need to look at or touch something with tools.
    `prior` is White's last answer, to understand follow-ups."""
    if resume:
        return True
    norm = normalize(text)
    return bool(_OF_THE_HOME.search(norm) or _HOUR.search(norm)) or is_followup(text, prior)


# Tool modules only needed if the message mentions their subject. The workshop ones are by far the
# largest (more than half of the tokens).
_THEMES = {
    "workshop": r"workshop|part|arduino|esp32|nano|uno|sensor|led|resistor|servo|motor|breadboard|wir|"
                r"circuit|assembl|pin|code|program|simulat|flipper|build|create|make|battery|lora|oled|"
                r"joystick|button|buzzer|module|relay|board|3d|drone|aircraft|robot",
    "projects": r"project|workshop|version|save|open|resume",
    "strongbox": r"strongbox|password|passcode|key|secret|save",
    "screen": r"screen|look|see|watch",
    "memory": r"note|vault|obsidian|write down|search|find|remember|memory|summary|what do you know|what did i say",
    "reminders": r"remind|agenda|alarm|alert|calendar|tomorrow|today|in \d|wake",
}


_THEMES["models3d"] = _THEMES["assembly"] = _THEMES["workshop"]


def module_util(module: str, text: str) -> bool:
    """False if the tool is about a subject the message does not even mention."""
    theme = module.rsplit(".", 1)[-1]
    pattern = _THEMES.get(theme)
    return True if pattern is None else bool(re.search(r"\b(" + pattern + r")", normalize(text)))
