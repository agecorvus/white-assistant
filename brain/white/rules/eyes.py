"""Camera (camera.py) and screen watching (screen.py)."""

from __future__ import annotations

import re

from .base import Answer, Context, rule, use


def _camera_on(ctx: Context, m) -> Answer:
    """Turns the camera on and opens the panel, where it is shown, on the requested monitor."""
    monitor = 2 if re.search(r"\b(second|other|2)\b", m.string) else 1
    res, _ = ctx.white.run("use_camera", {"turn_on": True}, ctx.who, ctx.channel)
    r = use(ctx, "ask_agent", "camera_turn_on",
            {"machine": "PC", "action": "open_workshop", "params": {"monitor": monitor, "view": "camera"}})
    # Only the camera's confirmation: nobody wants to hear the panel's address read aloud.
    return Answer(res.text, "camera_turn_on", pending_items=r.pending_items, data=r.data)


def _camera_size(ctx: Context, m) -> Answer:
    """"make the camera bigger", "camera full screen": from 1 (small) to 4 (full)."""
    try:
        current = int(ctx.white.camera.settings().get("size", 1))
    except Exception:
        current = 1
    if re.search(r"\b(full|whole|maximi[sz]e)\b", m.string):
        size = 4
    elif re.search(r"\b(bigger|larger|big|large|enlarge|grow)\b", m.string):
        size = min(4, current + 1)
    else:
        size = max(1, current - 1)
    return use(ctx, "use_camera", "camera_size", {"size": size})


CAMERA = [
    rule("camera_size", r"^(enlarge|grow|shrink|reduce|maximi[sz]e) (the |my )?camera( a bit| a lot)?$"
                        r"|^(make|put|show|set) (the |my )?camera (a bit |a lot |much )?(bigger|larger|smaller|big|small|"
                        r"(to |in |on )?full ?(screen|size)?)$"
                        r"|^(the |my )?camera (bigger|larger|smaller|(in |on )?full screen)$", _camera_size),
    rule("camera_turn_off", r"^(turn|switch) off (the |my )?camera$|^(turn|switch) (the |my )?camera off$"
                            r"|^(close|stop|remove|hide) (the |my )?camera$",
         lambda ctx, _m: use(ctx, "use_camera", "camera_turn_off", {"turn_on": False})),
    rule("camera_turn_on", r"^((turn|switch) on|open|start|activate|show me|show|put) (the |my )?camera"
                           r"( on( the)? (first|main|second|other|1|2)( monitor| screen)?( 1| 2)?)?$"
                           r"|^(turn|switch) (the |my )?camera on$"
                           r"|^(i want to see|let me see|show me) (myself|me|my face|the camera|my camera)$", _camera_on),
]

# "Stop looking" goes before "look".
SCREEN = [
    rule("screen_stop", r"^(stop|quit|dont) (looking at|look at|watching|watch) (my |the )?screen$"
                        r"|^(privacy|private mode|privacy mode)$",
         lambda ctx, _m: use(ctx, "look_screen", "screen_stop", {"look": False})),
    rule("screen_look", r"^(look at|watch|keep an eye on|start watching)( again)? (my |the )?screen( again)?$",
         lambda ctx, _m: use(ctx, "look_screen", "screen_look", {"look": True})),
    rule("screen_review", r"^(what do you see( on (my|the) screen)?|(review|check) (my |the )?screen|"
                          r"(is )?anything wrong( on (my|the) screen)?|(is|does) (this|it|everything)( look)? (right|ok|okay|good)"
                          r"( on (my|the) screen)?)$", "review_screen"),
]
