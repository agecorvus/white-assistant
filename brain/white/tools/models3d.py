"""3D workshop: search the model library, exploded view and custom models."""

from ..gaps import no_available
from .base import Result, tool


@tool(
    "search_model3d",
    "Searches the workshop's 3D model library (thousands of parts: KiCad electronics, FreeCAD "
    "mechanics, NASA spacecraft and satellites) without spending on AI. Plain words work (valve, gear, "
    "thruster, satellite...). The panel shows the results to place them in the workshop.",
    parameters={"what": {"type": "string", "description": "Which model the user is looking for"},
                "category": {"type": "string", "description": "Optional: electronics, mechanics, space, robots..."}},
    required=["what"],
)
def search_model3d(ctx, params) -> Result:
    b = ctx.library3d
    if b is None:
        return no_available("library3d")
    what = str(params.get("what", "")).strip()
    res = b.search(what, 12, str(params.get("category", "") or ""))
    if not res:
        total = b.summary()["total"]
        return Result(f"I can't find \"{what}\" among the {total} models of the library. "
                         "Try another word or a more general one.", {"models3d": [], "query": what})
    names = ", ".join(r["name"] for r in res[:5])
    return Result(f"I found {len(res)} models of \"{what}\": {names}{'...' if len(res) > 5 else ''}. "
                     "They are in the workshop for you to choose.", {"models3d": res, "query": what})


ACTIONS_EXPLODED = ("explode", "mount", "launch", "remove", "focus", "scale_by", "rotate", "delete", "move", "view")


@tool(
    "exploded_view",
    "Takes apart in the 3D workshop the selected part (or the last library model) to see what is "
    'inside: "explode" (exploded view), "launch" (opens the casing), "remove" or "focus" a piece by '
    'its name (chips, solar panels, antenna, wheels...) and "mount" to put it back together. Also "scale_by" '
    '(value = factor: 0.5 half, 2 double), "rotate" (value = degrees; "what" is the axis x, y or z, y by default), "move" (value = centimetres; "what" is left, right, up, down, forward or back) and "delete" (takes the selected part out of the workshop). "view" moves the camera ("what": up, front, right, iso, zoom_in or zoom_out). The panel does it; no AI is spent.',
    parameters={"action": {"type": "string", "enum": list(ACTIONS_EXPLODED)},
                "what": {"type": "string", "description": "Piece to remove or focus (empty = the selected one)"},
                "value": {"type": "number", "description": "Size factor (scale_by), degrees (rotate) or centimetres (move)"}},
    required=["action"],
)
def exploded_view(ctx, params) -> Result:
    action = str(params.get("action", ""))
    if action not in ACTIONS_EXPLODED:
        return Result(f"I don't know how to \"{action}\" in the exploded view.", ok=False)
    what = str(params.get("what", "") or "").strip()[:80]
    # The panel replaces this text with what it really did (how many pieces, which ones).
    command = {"action": action, "what": what}
    if params.get("value") is not None:
        try:
            command["value"] = float(params["value"])
        except (TypeError, ValueError):
            return Result("The value must be a number.", ok=False)
    return Result("Done in the 3D workshop.", {"exploded": command})


@tool(
    "create_model3d",
    "Designs a custom 3D model (a part, bracket, casing, gear, box, simple drone...) by writing "
    "CadQuery code (Python). Code rules: units in MILLIMETRES; `cq` is already imported (do not use import); "
    "the final result goes in a variable called `result` (a Workplane, Compound or Assembly); realistic "
    "dimensions and correct proportions; use fillet/chamfer for a polished look, holes with cboreHole/hole, "
    "unions with union(). No files or network. It takes up to ~2 minutes. The model stays in the library "
    '(category "generated") and the panel places it in the workshop.',
    parameters={"name": {"type": "string", "description": 'Short name of the model (e.g. "2204 motor mount")'},
                "code": {"type": "string", "description": "Complete CadQuery code that defines `result`"}},
    required=["name", "code"],
    level="admin",
)
def create_model3d(ctx, params) -> Result:
    import json
    import re as _re
    import time

    b = ctx.library3d
    if b is None:
        return no_available("library3d")
    code = str(params.get("code", ""))
    name = str(params.get("name", "")).strip()[:60] or "model"
    if len(code) > 8000 or "result" not in code:
        return Result("The code must define `result` and take less than 8000 characters.", ok=False)
    if _re.search(r"\b(import|open|exec|eval|__\w+__|os\.|sys\.|subprocess)\b", code):
        return Result("The code cannot import or touch files: only CadQuery (`cq`).", ok=False)
    base = ctx.cfg.dir_data / "cad"
    (base / "queue").mkdir(parents=True, exist_ok=True)
    (base / "done").mkdir(parents=True, exist_ok=True)
    slug = _re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "model"
    id_ = f"{slug}-{int(time.time())}"
    (base / "queue" / f"{id_}.py").write_text(code, encoding="utf-8")
    end = base / "done" / f"{id_}.json"
    limit = time.time() + 110
    while time.time() < limit and not end.exists():
        time.sleep(2)
    if not end.exists():
        return Result("The model generator did not answer in time (is the worker stopped?). "
                         "The job stays in the queue.", ok=False)
    r = json.loads(end.read_text(encoding="utf-8"))
    if not r.get("ok"):
        return Result(f"The model does not compile: {r.get('message', '')}. Fix the code and try again.", ok=False)
    b.index_all()
    res = [m for m in b.search(id_, 3) if id_ in m.get("path", "")] or b.search(slug, 3, "generated")
    return Result(f"Ready: \"{name}\" ({r.get('message', '')}). I left it in the workshop.",
                     {"models3d": res, "query": name})
