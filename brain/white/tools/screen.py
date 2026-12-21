"""White looks at the screen (see screen.py): turn on, turn off and read the last thing seen."""

from ..gaps import no_available
from .base import Result, tool


@tool(
    "look_screen",
    "Turns on or off White's watching of the user's PC screen (programming and "
    "cybersecurity mentor). Turning it off is immediate and deletes what was seen.",
    parameters={"look": {"type": "boolean", "description": "true to look, false to stop looking"}},
    required=["look"],
    control=True,          # the log records when it was turned on or off (never what was seen)
    level="admin",
)
def look_screen(ctx, params) -> Result:
    p = ctx.screen
    if p is None:
        return no_available("screen")
    look = bool(params.get("look"))
    p.put(look)
    if not look:
        return Result("All right, I stop looking at your screen. I have forgotten what I had seen. "
                         'Whenever you want, say "look at my screen".', {"screen": p.status()})
    e = p.status()
    if not e["connected"]:
        return Result("I will look at your screen again as soon as the PC watcher gives signs of life "
                         "(right now it is not connected).", {"screen": e})
    return Result("I am looking at your screen again. You will see the indicator on; to stop me, "
                     'say "stop looking at my screen" or press Ctrl+Alt+P.', {"screen": e})


@tool(
    "review_screen",
    "Says what White saw wrong on the screen (errors and security mistakes) with local "
    "rules, no AI.",
    level="admin",
)
def review_screen(ctx, params) -> Result:
    p = ctx.screen
    if p is None:
        return no_available("screen")
    e = p.status()
    if not e["looking"]:
        return Result('I am not looking at your screen now. Say "look at my screen" if you want.', {"screen": e})
    if e["pause"]:
        return Result("I am paused: you have a private window in front of you (passwords or banking) "
                         "and I don't look there.", {"screen": e})
    if not e["alerts"]:
        return Result("I see nothing odd on your screen. If you want the AI to look closely, "
                         'say "explain what is on my screen".', {"screen": e})
    portions = [f"{'Error' if a['kind'] == 'error' else 'Security'}: {a['advice']}" for a in e["alerts"][:3]]
    return Result(" ".join(portions) + ' For more detail, say "explain what is on my screen".',
                     {"screen": e})


@tool(
    "read_screen",
    "Returns the text now visible in the active window of the user's PC (read by OCR at home, "
    "with passwords and keys masked) and the local alerts. Use it when the user asks you to review, "
    "fix or explain what is on their screen (code, terminal, configuration). OCR may "
    "confuse letters: keep it in mind when quoting.",
    level="admin",
)
def read_screen(ctx, params) -> Result:
    p = ctx.screen
    if p is None:
        return no_available("screen")
    e = p.status()
    text, app = p.text()
    if not text:
        reason = ("I am not looking" if not e["looking"] else
                  "you are in a private window" if e["pause"] else
                  "the PC watcher is not connected" if not e["connected"] else
                  "I have not read anything in the active window yet")
        return Result(f"I have no text from your screen: {reason}.", ok=False)
    alerts = "; ".join(a["advice"] for a in e["alerts"][:5]) or "none_of"
    # Only the last thing, trimmed: the AI gets just enough (and the spending counts as always).
    return Result(f"Active window: {app or 'unknown'}. Local alerts: {alerts}.\n"
                     f"Text on screen (OCR):\n{text[-6000:]}")
