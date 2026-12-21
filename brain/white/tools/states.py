"""White's states: on, idle (night mode) and off."""
from ..undo import recipe
from ..states import OFF, ON, IDLE
from ..gaps import no_available
from .base import Result, tool

_PHRASES = {
    ON: "White awake: voice and watching are active.",
    IDLE: "Night mode: voice and watching muted; I only answer to my name.",
    OFF: "White is off. I will only recognise the wake-up phrase.",
}


def _change(ctx, target: str) -> Result:
    e = getattr(ctx, "states", None)
    if e is None:
        return no_available("states")
    before = e.put(target, ctx.who, ctx.channel)
    return Result(_PHRASES[target], {
        "status": target, "before": before,
        "undo": recipe("status_previous", {"status": before}, f'go back to the state "{before}"'),
    })


@tool(
    "change_status",
    'Turns White on (everything active) or idle ("night mode": voice and watching '
    "muted, only listening for its name). To turn it off completely, use turn_off_white.",
    parameters={"status": {"type": "string", "enum": [ON, IDLE],
                           "description": "on or idle"}},
    required=["status"],
    control=True,
    level="admin",
)
def change_status(ctx, params) -> Result:
    target = str(params.get("status", "")).strip().lower()
    if target not in (ON, IDLE):
        return Result(f"Unknown state: {target or '(empty)'}.", ok=False)
    return _change(ctx, target)


@tool(
    "turn_off_white",
    "Turns White off completely (voice, watching and orders); it only comes back with the wake-up phrase. "
    "Asks for confirmation.",
    control=True,
    confirm=True,
    level="admin",
    summary=lambda p: "turn White off completely (it only comes back with the wake-up phrase)",
)
def turn_off_white(ctx, params) -> Result:
    return _change(ctx, OFF)
