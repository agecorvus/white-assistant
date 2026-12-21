"""Workshop projects saved in the vault (80-White/Workshop projects)."""

from ..gaps import no_available
from .base import Result, tool


def _without_vault() -> Result:
    return no_available("vault")


@tool(
    "list_projects",
    "Lists the 3D workshop projects saved in Obsidian, with their last verdict and how many versions they have.",
)
def list_projects(ctx, params) -> Result:
    if not ctx.projects:
        return _without_vault()
    listing = ctx.projects.list_all()
    if not listing:
        return Result('There are no workshop projects saved yet. Say "save the project as ...".',
                         {"projects": []})
    text = "; ".join(f"{p['name']} ({p['status']}, {p['versions']} version"
                      f"{'es' if p['versions'] != 1 else ''})" for p in listing[:10])
    return Result(f"Workshop projects: {text}.", {"projects": listing})


@tool(
    "open_project",
    "Opens in the 3D workshop a project saved in Obsidian (its last version).",
    parameters={"name": {"type": "string", "description": "Name of the project, as the user says it"}},
    required=["name"],
)
def open_project(ctx, params) -> Result:
    if not ctx.projects:
        return _without_vault()
    folder = ctx.projects.search(params["name"])
    if not folder:
        names = ", ".join(p["name"] for p in ctx.projects.list_all()[:8]) or "none_of"
        return Result(f"I can't find the project \"{params['name']}\". I have: {names}.", ok=False)
    v = ctx.projects.versions(folder)
    return Result(f"Opening \"{folder}\" in the workshop ({len(v)} versions; the last one: {v[0]['status']}).",
                     {"project": folder})


@tool(
    "save_project",
    "Saves the assembly now in the 3D workshop as a project in Obsidian (capture, parts, "
    "connections, verdict and code, with version history). The panel sends the assembly.",
    parameters={"name": {"type": "string", "description": "Name of the project"},
                "note": {"type": "string", "description": "Optional comment for this version"}},
    required=["name"],
    control=True,
)
def save_project(ctx, params) -> Result:
    if not ctx.projects:
        return _without_vault()
    name = params["name"].strip()[:80]
    # The assembly lives in the browser: the panel sends it to POST /api/projects when it sees this.
    return Result(f"Saving the workshop's assembly as \"{name}\" in Obsidian.",
                     {"save_project": name, "note": (params.get("note") or "")[:500]})


@tool(
    "assemble_project",
    "Assembles in the 3D workshop, part by part and explaining it aloud, a project saved in Obsidian "
    "(its last version). Boards go first.",
    parameters={"name": {"type": "string", "description": "Name of the project, as the user says it"}},
    required=["name"],
)
def assemble_project(ctx, params) -> Result:
    from ..circuits.catalog import catalog
    if not ctx.projects:
        return _without_vault()
    folder = ctx.projects.search(params["name"])
    if not folder:
        names = ", ".join(p["name"] for p in ctx.projects.list_all()[:8]) or "none_of"
        return Result(f"I can't find the project \"{params['name']}\". I have: {names}.", ok=False)
    try:
        parts = ctx.projects.load(folder)["assembly"]["parts"]
    except (KeyError, ValueError, TypeError):
        return Result(f'The project "{folder}" has no assembly I can put together.', ok=False)
    info = {m["kind"]: m for m in catalog()}
    # Boards first (the rest is checked against them), then the others in the saved order.
    kinds = [p["kind"] for p in parts.values() if p.get("kind") in info]
    kinds.sort(key=lambda t: info[t].get("category") != "board")
    if not kinds:
        return Result(f'The project "{folder}" has no parts.', ok=False)
    steps = [{"part": t, "name": info[t].get("name", t),
              "text": f"{info[t].get('name', t)}. {info[t].get('function', '')}".strip()} for t in kinds]
    return Result(f'Assembling "{folder}" part by part: {len(steps)} parts.',
                     {"simulation": {"title": f"{folder}, part by part", "steps": steps}})
