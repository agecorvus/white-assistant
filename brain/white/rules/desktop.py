"""Windows of the desktop app (apps/desktop) and its small talk.

They go last, so they only decide when no other rule fits.
"""

from __future__ import annotations

from .base import Context, rule, use

_VIEW = (r"(?P<x>(3d )?workshop|tasks|reminders|log|settings|machines|network|devices|pending|spending)")
_OTHER_MONITOR = r"( on (the |my )?(other|second) (monitor|screen))?"


def _view(ctx: Context, m):
    view = {"3d workshop": "workshop", "pending": "pending_items"}.get(m["x"], m["x"])
    return use(ctx, "open_window", "window", {"what": view})


def _app(ctx: Context, m):
    return use(ctx, "open_window", "window_app", {"what": "app", "name": (m["x"] or m["x2"]).strip()})


def _mood(_ctx: Context, m) -> str:
    """"Fine, and you?": answer to the greeting of the app."""
    if m["bad"]:
        return "I'm sorry to hear that. If I can lend a hand with something, tell me."
    if m["you"]:
        return "Very well, thanks for asking. Everything is running. What can I do for you?"
    return "Glad to hear it. What can I do for you?"


RULES = [
    rule("window", r"^(open|show me|show|bring up|i want to see|take me to|go to|switch to|change to)( the| my)?"
                   r"( tab| window| section)?( of| of the)? ?" + _VIEW + r"( tab| window| section)?" + _OTHER_MONITOR + r"$", _view),
    rule("window_app", r"^(open|launch|start|run) (the )?(app|application|program) (?P<x>.+)$"
                       r"|^(open|launch|start|run) (the )?(?P<x2>.+) (app|application|program)$", _app),
    rule("mood", r"^((im|i am) )?((?P<good>fine|good|very well|well|great|all good|not bad)|(?P<bad>bad|not great|terrible|awful|tired|"
                 r"exhausted|so so|not (so )?(good|great)))( thanks| thank you)?(?P<you> and you| and yourself| how are you)?$", _mood),
]
