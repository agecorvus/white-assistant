"""The 3D workshop: parts, projects, models, exploded view and moving things by voice.

The orders about the selected part end up in the panel (panel/js/workshop) through the
`exploded_view` tool: {"action": ..., "what": ..., "value": ...}.
"""

from __future__ import annotations

import re

from .base import Answer, Context, rest, rule, use


# ---------- the panel on the user's PC ----------

def _open_workshop_pc(ctx: Context, m) -> Answer | None:
    """"open the 3D panel": opens it in the browser of the user's PC, where the screen is."""
    # A written "open the workshop" belongs to the desktop app (rule `window`); by voice there is no app.
    if ctx.channel != "voice" and not re.search(r"panel|3d", m.string.replace("3d workshop", "workshop")):
        return None
    monitor = 2 if re.search(r"\b(second|other|2)\b", m.string) else 1
    r = use(ctx, "ask_agent", "open_workshop_pc",
            {"machine": "PC", "action": "open_workshop", "params": {"monitor": monitor}})
    # Silent when it works; when it fails, the reason is said.
    tasks = (r.data or {}).get("tasks") or []
    ok = bool(tasks) and all(t.get("status") in ("done", "pending", "delivered") for t in tasks)
    return Answer("Done." if ok else r.text, "open_workshop_pc", pending_items=r.pending_items, data=r.data)


def _panel(ctx: Context, m) -> Answer | None:
    return _open_workshop_pc(ctx, m) if ctx.channel == "voice" else use(ctx, "open_panel", "panel")


# ---------- parts and projects ----------

def _part(ctx: Context, m) -> Answer | None:
    """"add an HC-SR04", "I need something to measure distance": to the workshop, without AI.

    Only answers if the catalog finds something; otherwise the order goes on to the AI.
    """
    from ..circuits import finder
    x = ctx.original or m["x"] or m["y"]   # the original keeps "3.3 V", which normalize() would break
    if not (finder.by_name(x) or finder.by_function(x, voltage=0)):
        return None
    return use(ctx, "put_part", "part", {"part": x})


def _verify(ctx: Context, m) -> Answer | None:
    """"verify the part vl53l0x": asks for confirmation and marks it as checked."""
    from ..circuits import finder
    kind = finder.by_name(m["x"])
    return use(ctx, "verify_part", "verify_part", {"kind": kind}) if kind else None


def _save_project(ctx: Context, m) -> Answer:
    name = rest(ctx.original, r"save\s+(?:the|this)\s+(?:project|assembly)\s+as")
    return use(ctx, "save_project", "save_project", {"name": name or m["x"]})


def _open_project(ctx: Context, m) -> Answer:
    name = rest(ctx.original, r"(?:open|load|recover)\s+(?:the\s+)?project")
    return use(ctx, "open_project", "open_project", {"name": name or m["x"]})


# ---------- the selected part ----------

def _exploded(name: str, action: str, **extra):
    return lambda ctx, _m: use(ctx, "exploded_view", name, {"action": action, **extra})


def _view(ctx: Context, m) -> Answer:
    if m["z"]:
        what = "zoom_in" if m["z"] in ("in", "closer") else "zoom_out"
    else:
        what = {"top": "up", "front": "front", "side": "right"}.get(m["v"], "iso")
    return use(ctx, "exploded_view", "workshop_view", {"action": "view", "what": what})


def factor_size(degree: str, small: bool) -> float:
    """"make it smaller / bigger": x0.7; "much" x0.5; "a bit" x0.85 (or the inverse)."""
    base = {"much": 0.5, "a lot": 0.5, "a bit": 0.85, "a little": 0.85, "slightly": 0.85}.get(degree, 0.7)
    return round(base if small else 1 / base, 3)


def _size(ctx: Context, m) -> Answer:
    small = (m["d"] or m["v"]).startswith(("small", "tin", "shrink", "reduce"))
    degree = (m["m"] or m["m2"] or "").strip()
    return use(ctx, "exploded_view", "exploded", {"action": "scale_by", "value": factor_size(degree, small)})


def factor_n(n: str, small: bool) -> float:
    """"twice as big", "half the size", "3 times smaller"."""
    if n.startswith("half"):
        return 0.5
    times = {"twice": 2, "double": 2, "triple": 3}.get(n.split()[0]) or int(re.match(r"\d+", n)[0])
    times = min(max(times, 1), 20)
    return round(1 / times if small else times, 3)


def _size_n(ctx: Context, m) -> Answer:
    value = factor_n(m["n"], "small" in m.string)
    return use(ctx, "exploded_view", "exploded", {"action": "scale_by", "value": value})


def _rotate(ctx: Context, m) -> Answer:
    params = {"action": "rotate", "value": int(m["g"]) * (-1 if m["s"] == "left" else 1)}
    if m.groupdict().get("e"):
        params["what"] = m["e"]
    return use(ctx, "exploded_view", "exploded", params)


_DIRECTIONS = {"forwards": "forward", "backward": "back", "backwards": "back", "closer": "forward",
               "away": "back", "further": "back"}


def _move(ctx: Context, m) -> Answer | None:
    """"move the part 5 cm to the right", "raise it 3 centimetres"."""
    d = m["d"] or {"raise": "up", "lift": "up", "lower": "down"}.get(m["verb"], "")
    if not d:
        return None   # no direction, no order: the AI will understand it
    cm = float(m["n"] or 2)
    if (m["unit"] or "").startswith(("mm", "milli")):
        cm /= 10
    return use(ctx, "exploded_view", "exploded", {"action": "move", "what": _DIRECTIONS.get(d, d), "value": cm})


def _portion(ctx: Context, m) -> Answer:
    """"remove the solar panels", "focus on the antenna"."""
    focus = re.match(r"(focus|isolate|show)", m["v"])
    what = "" if re.match(r"(this|that) ", m["x"]) else re.sub(r"^(the|its) ", "", m["x"])
    return use(ctx, "exploded_view", "exploded", {"action": "focus" if focus else "remove", "what": what})


_IT = r"(it|this|that|(the|this|that) (part|board|model))"
_VEHICLES = (r"((space ?)?ship|rocket|car|plane|airplane|boat|satellite|(space )?station|robot|motorbike|motorcycle|"
             r"tank|helicopter|train)")
_PORTIONS = (r"(chips?|(solar )?panels?|antennas?|dish(es)?|wheels?|cameras?|motors?|engines?|thrusters?|tanks?|arms?|"
             r"legs?|screws?|mirrors?|shields?|batter(y|ies)|connectors?|sheets?|modules?|gears?|head|mast|sensors?)")

PANEL = [
    rule("open_workshop_pc", r"\b(open|launch|show me|move|put|bring)( the)? "
                             r"((3d|workshop) panel|3d workshop|workshop|3d)\b"
                             r"( (on|in|to)( the)? (second|other|first|main)( monitor| screen)?)?", _open_workshop_pc),
    rule("panel", r"\b(open|launch|show me)( the)? panel\b", _panel),
]

PROJECTS = [
    rule("save_project", r"^save (the|this) (project|assembly) as (?P<x>.+)$", _save_project),
    rule("assemble_project", r"^(assemble|build|mount) (the )?project (?P<x>.+?)"
                             r"( piece by piece| part by part| one by one| step by step)?$",
         lambda ctx, m: use(ctx, "assemble_project", "assemble_project", {"name": m["x"]})),
    rule("open_project", r"^(open|load|recover) (the )?project (?P<x>.+)$", _open_project),
    rule("list_projects", r"^(what|which|tell me the|list the|list|show me the|show me my) (workshop )?projects"
                          r"( do i have| are there| saved)*( in the workshop)?$", "list_projects"),
    rule("verify_part", r"^(verify|validate|approve|confirm)( the)? part (?P<x>.+)$", _verify),
]

SELECTED = [
    rule("workshop_view", r"\b(?P<v>top|front|side|isometric) view\b|^zoom (?P<z>in|out|closer)$", _view),
    rule("workshop_size", r"^make (it|this|that|the (part|model)) (?P<m>much |a lot |a bit |a little |slightly )?"
                          r"(?P<d>smaller|small|tiny|bigger|big|larger|large)$"
                          r"|^(?P<v>shrink|reduce|enlarge|grow)( " + _IT + r")?( (?P<m2>a lot|a bit|a little))?$", _size),
    rule("workshop_size_n", r"^make (it|this|that|the (part|model)) (?P<n>twice|double|triple|half|\d+ times)"
                            r"( as)?( the size| smaller| small| bigger| big| larger| large)?$", _size_n),
    rule("workshop_delete", r"^((delete|erase) (this|that|the) part|(delete|erase|remove) (this|that|the) (board|model))( from the workshop)?$"
                            r"|^remove (this|that|the) part from the workshop$",
         _exploded("exploded", "delete")),
    rule("workshop_rotate", r"^(rotate|turn|spin)( " + _IT + r")?( by)? (?P<g>\d{1,3})( degrees?)?"
                            r"( to the (?P<s>left|right))?$", _rotate),
    rule("workshop_rotate_axis", r"^(rotate|turn|spin|tilt)( " + _IT + r")?( by)? (?P<g>\d{1,3}) degrees?"
                                 r" (on|around|about|in) (the )?((?P<e>x|y|z)( axis)?)( to the (?P<s>left|right))?$", _rotate),
    rule("workshop_move", r"^(?P<verb>move|shift|slide|raise|lift|lower)( " + _IT + r")?( by)?"
                          r"( (?P<n>\d{1,3}) ?(?P<unit>cm|centimet(er|re)s?|millimet(er|re)s?|mm)?)?"
                          r"( (to the |to )?(?P<d>left|right|up|down|forwards?|backwards?|back|closer|away|further))?$", _move),
]

EXPLODED = [
    rule("exploded_mount", r"^(put (it|this|that) (back )?together( again)?|(assemble|mount) (it|this|that)( again| back)?|"
                           r"reassemble( it)?|show me (it all|all of it|the whole thing)|undo the exploded view)$",
         _exploded("exploded", "mount")),
    rule("exploded_open", r"^((remove|take off|open) (the|its) (casing|case|cover|lid|shell)|open (it|this)( up)?|"
                          r"(show me |i want to see )?(what is|whats) inside|(show me|i want to see) the inside)"
                          r"( (of )?(it|(the|this) .+))?$", _exploded("exploded", "launch")),
    rule("exploded", r"^(take (it|this|that|(the|my) \w+) apart|disassemble|exploded view|explode|separate (it|this) into (pieces|parts))"
                     r"( (it|this|that)| (of )?(the|this|that) .+)?$", _exploded("exploded", "explode")),
    # Only with known names of parts, so as not to steal orders of the house ("remove the light").
    rule("exploded_portion", r"^(?P<v>remove|take off|take out|hide|focus( on)?|isolate|show me only|show only) "
                             r"(?P<x>(this|that) (piece|bit|part)|((the|its) )?" + _PORTIONS + r")( (of|on|in|from|that) .*)?$", _portion),
]

MODELS = [
    rule("model3d", r"^(search( for)?|find( me)?|show me|put|bring( me)?|get( me)?|look for) (a |an |the )?(3d )?models?"
                    r"( in 3d)?( of| for)?( a| an| the)? (?P<x>.+)$",
         lambda ctx, m: use(ctx, "search_model3d", "model3d", {"what": m["x"]})),
    # "search for a valve model"
    rule("model3d", r"^(search( for)?|find( me)?|look for|get( me)?) (a |an |the )?(?P<x>.+?) (3d )?models?( in 3d)?$",
         lambda ctx, m: use(ctx, "search_model3d", "model3d", {"what": m["x"]})),
]

BUILD = [
    rule("home_design", r"^(design|create|make|build)( me)? (a )?(?P<n>one|1|two|2)[ -](floor|storey|story) house$",
         lambda ctx, m: use(ctx, "design_home", "home_design", {"floors": 2 if m["n"] in ("two", "2") else 1})),
    rule("home_mount", r"^(start building|assemble|build|make|create|design)( me)? (a |the )?house( in 3d| in the workshop)?$",
         lambda ctx, _m: use(ctx, "design_home", "home_mount", {})),
    rule("home_open", r"^open the house (?P<x>.+)$",
         lambda ctx, m: use(ctx, "open_home", "home_open", {"name": m["x"]})),
    rule("mount_model", r"^(start building|assemble|build|make|create)( me)? (a |an |the )?"
                        r"(?P<x>" + _VEHICLES + r"\b.*?)( in 3d| in the workshop)?$",
         lambda ctx, m: use(ctx, "search_model3d", "model3d", {"what": m["x"]})),
    rule("part", r"^(put|add|place|bring|give me|get me|include|insert|mount)( in the workshop)? (a|an|the) (?!("
                 + _VEHICLES + r"|house)\b)(?P<x>.+)$"
                 r"|^i (need|want) (a|an|something) (?P<y>.+)$", _part),
    rule("guide", r"\b((show me |explain )?how (to|do i|do you|is|can i) (connect|wire|mount)|how is \S+ (connected|wired))\b",
         lambda ctx, m: use(ctx, "connection_guide", "guide", {"project": m.string})),
]
