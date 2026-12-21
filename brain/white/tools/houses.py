"""Houses in the 3D workshop. All simulated: it touches no machine and spends no AI."""

from .. import home as c
from ..gaps import no_available
from .base import Result, tool


@tool(
    "design_home",
    "Designs a house by rules in the 3D workshop: rooms, floors (1 or 2) and roof. "
    "Returns the geometry, the simulator's verdict and the budget.",
    parameters={"rooms": {"type": "array", "items": {"type": "string"}},
                "floors": {"type": "integer"}, "roof": {"type": "boolean"},
                "name": {"type": "string"}},
)
def design_home(ctx, params) -> Result:
    try:
        home = c.generate(params)
    except c.ErrorHome as e:
        return Result(str(e), ok=False)
    sim, pres = c.simulate(home), c.budget(home)
    alerts = f" Warnings: {' '.join(sim['problems'] + sim['alerts'])}" if sim["problems"] or sim["alerts"] else ""
    return Result(f"House with {home['floors']} floor(s) and {', '.join(home['rooms'])}: {sim['status']}. "
                     f"Approximate budget ${pres['total']}.{alerts} (not verified)",
                     {"home": home, "simulation": sim, "budget": pres})


@tool(
    "save_home",
    "Saves in Obsidian (80-White/Workshop houses) the designed house, with its verdict and budget.",
    parameters={"name": {"type": "string"}, "rooms": {"type": "array", "items": {"type": "string"}},
                "floors": {"type": "integer"}, "roof": {"type": "boolean"}},
    required=["name"],
)
def save_home(ctx, params) -> Result:
    if not ctx.projects:
        return no_available("vault")
    try:
        home = c.generate(params)
        path = c.save(ctx.projects.own, params["name"], home)
    except c.ErrorHome as e:
        return Result(str(e), ok=False)
    return Result(f'House "{path.stem}" saved in Obsidian.', {"home": home})


@tool(
    "open_home",
    "Opens a house saved in Obsidian and shows it with its verdict and budget.",
    parameters={"name": {"type": "string"}},
    required=["name"],
)
def open_home(ctx, params) -> Result:
    if not ctx.projects:
        return no_available("vault")
    try:
        home = c.launch(ctx.projects.own, params["name"])
    except c.ErrorHome as e:
        return Result(str(e), ok=False)
    sim = c.simulate(home)
    return Result(f"House \"{home.get('name')}\": {sim['status']}.",
                     {"home": home, "simulation": sim, "budget": c.budget(home)})
