"""Houses in the 3D workshop: parametric catalogue, generator, simulator and budget.

Pure calculation, no AI and no hardware. Units: metres. Elements enter as
"unverified" (like the workshop parts) and prices are rough estimates. The
geometry comes out as boxes (x, y, z, width, height, depth) so the 3D panel can
draw it with the engine it already has.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

FOLDER = "Workshop houses"
HEIGHT_WALL = 2.5
THICKNESS = 0.2

# id: (name, price unit, euros per unit, colour)
CATALOG = {
    "wall": ("Brick wall", "m2", 55.0, "#d8c7a8"),
    "ground": ("Concrete floor", "m2", 70.0, "#9a9a9a"),
    "roof": ("Tiled roof", "m2", 90.0, "#a0452b"),
    "gate": ("Front door", "ud", 350.0, "#6b4423"),
    "window": ("Window", "ud", 220.0, "#9ad0ee"),
    "ladder": ("Ladder", "ud", 900.0, "#7a5c3a"),
    "bed": ("Bed", "ud", 300.0, "#c0c8e8"),
    "sofa": ("Sofa", "ud", 450.0, "#556b8d"),
    "table_top": ("TableTop", "ud", 150.0, "#8b6b4a"),
    "kitchen": ("Kitchen", "ud", 1800.0, "#d0d0d0"),
    "bano": ("Bathroom", "ud", 1500.0, "#e6f0f2"),
}
VERIFIED = False  # the whole new catalogue enters as "unverified"

# room: (width, depth, furniture)
ROOMS = {
    "salon": (5.0, 4.0, ["sofa", "table_top"]),
    "kitchen": (3.5, 3.0, ["kitchen", "table_top"]),
    "dormitorio": (3.5, 3.5, ["bed"]),
    "bano": (2.2, 2.5, ["bano"]),
}
ALIAS = {"living room": "salon", "bathroom": "bano", "habitacion": "dormitorio", "bedroom": "dormitorio",
         "cuarto": "dormitorio", "comedor": "salon"}


class ErrorHome(ValueError):
    pass


def _box(kind, x, y, z, a, h, f, label=""):
    return {"kind": kind, "box": [round(x, 2), round(y, 2), round(z, 2), round(a, 2), round(h, 2), round(f, 2)],
            "color": CATALOG[kind][3], "label": label}


def generate(request: dict) -> dict:
    """House from rules: rooms, floors (1-2) and roof."""
    floors = int(request.get("floors") or 1)
    if not 1 <= floors <= 2:
        raise ErrorHome("I only do houses with one or two floors.")
    names = []
    for e in request.get("rooms") or ["salon", "kitchen", "dormitorio", "bano"]:
        e = ALIAS.get(str(e).lower(), str(e).lower())
        if e not in ROOMS:
            raise ErrorHome(f"I don't know the room \"{e}\". I have: {', '.join(ROOMS)}.")
        names.append(e)
    if not names or len(names) > 12:
        raise ErrorHome("Use between 1 and 12 rooms.")
    by_floor = -(-len(names) // floors)
    elements, x_total = [], 0.0
    width_floor = max(sum(ROOMS[e][0] for e in names[p * by_floor:(p + 1) * by_floor])
                       for p in range(floors))
    background = max(ROOMS[e][1] for e in names)
    for p in range(floors):
        y0 = p * (HEIGHT_WALL + 0.2)
        x = 0.0
        for e in names[p * by_floor:(p + 1) * by_floor]:
            a, f, furniture = ROOMS[e]
            elements.append(_box("ground", x, y0 - 0.2, 0, a, 0.2, background, e))
            elements.append(_box("wall", x, y0, 0, a, HEIGHT_WALL, THICKNESS, f"{e}: front"))
            elements.append(_box("wall", x, y0, background - THICKNESS, a, HEIGHT_WALL, THICKNESS, f"{e}: back"))
            elements.append(_box("wall", x, y0, 0, THICKNESS, HEIGHT_WALL, background, f"{e}: side"))
            elements.append(_box("window", x + a / 2 - 0.5, y0 + 1.0, -0.02, 1.0, 1.1, 0.1, e))
            for i, m in enumerate(furniture):
                elements.append(_box(m, x + 0.5 + i * 1.6, y0, 1.0, 1.4, 0.8, 0.9, e))
            x += a
        elements.append(_box("wall", x, y0, 0, THICKNESS, HEIGHT_WALL, background, "end wall"))
        x_total = max(x_total, x)
    elements.append(_box("gate", 0.6, 0, -0.02, 0.9, 2.1, 0.1, "entrance"))
    if floors == 2:
        elements.append(_box("ladder", x_total - 1.2, 0, 0.3, 1.0, HEIGHT_WALL, 2.8, "up"))
    if request.get("roof", True):
        elements.append(_box("roof", -0.3, floors * (HEIGHT_WALL + 0.2) - 0.2, -0.3,
                               width_floor + 0.6, 0.4, background + 0.6, "cubierta"))
    return {"name": request.get("name") or "Home", "floors": floors, "rooms": names,
            "elements": elements, "verified": VERIFIED}


def budget(home: dict) -> dict:
    """List of materials and rough cost."""
    cant: dict[str, float] = {}
    for el in home["elements"]:
        x, y, z, a, h, f = el["box"]
        t = el["kind"]
        if CATALOG[t][1] == "m2":
            m2 = a * f if t in ("ground", "roof") else a * h * (f / max(f, THICKNESS)) if f <= THICKNESS else f * h
            cant[t] = cant.get(t, 0) + m2
        else:
            cant[t] = cant.get(t, 0) + 1
    lines = [{"kind": t, "name": CATALOG[t][0], "cantidad": round(c, 1), "unit": CATALOG[t][1],
               "euros": round(c * CATALOG[t][2], 2)} for t, c in sorted(cant.items())]
    return {"lines": lines, "total": round(sum(li["euros"] for li in lines), 2)}


def simulate(home: dict) -> dict:
    """Verdict: works / works with warnings / does not work."""
    n = [e for e in home["elements"]]
    account = lambda t: sum(1 for e in n if e["kind"] == t)  # noqa: E731
    problems, alerts = [], []
    if account("gate") < 1:
        problems.append("There is no front door: nobody can get in.")
    if account("roof") < 1:
        alerts.append("No roof: the rain gets in.")
    if account("ground") < 1:
        problems.append("There is no floor.")
    if home.get("floors", 1) > 1 and account("ladder") < 1:
        problems.append("There are two floors but no stairs to go up.")
    est = home.get("rooms", [])
    if "bano" not in est:
        alerts.append("There is no bathroom.")
    if "kitchen" not in est:
        alerts.append("There is no kitchen.")
    if "dormitorio" not in est:
        alerts.append("There is no bedroom.")
    windows = account("window")
    if windows < len(est):
        alerts.append("Some room has no window (little light and ventilation).")
    status = "does not work" if problems else ("works with warnings" if alerts else "works")
    return {"status": status, "problems": problems, "alerts": alerts,
            "note": "Rough estimate: it does not replace an architect or the building regulations."}


def _path(own: Path, name: str) -> Path:
    clean = re.sub(r"[^\w\s.-]", "", name, flags=re.UNICODE).strip()[:60].lstrip(". ")
    if not clean:
        raise ErrorHome("Give the house a name.")
    return Path(own) / FOLDER / f"{clean[:1].upper() + clean[1:]}.json"


def save(own: Path, name: str, home: dict, now: datetime | None = None) -> Path:
    """Saves the house and a note in Obsidian, only inside 80-White."""
    path = _path(own, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    home = dict(home, name=name)
    path.write_text(json.dumps(home, ensure_ascii=False, indent=1), encoding="utf-8")
    sim, pres = simulate(home), budget(home)
    md = [f"# House: {path.stem}", "", f"- Saved: {(now or datetime.now()):%Y-%m-%d %H:%M}",
          f"- Verdict: **{sim['status']}**", f"- Estimated budget: {pres['total']} €",
          f"- Rooms: {', '.join(home.get('rooms', []))}", ""]
    md += [f"- {x}" for x in sim["problems"] + sim["alerts"]]
    path.with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return path


def launch(own: Path, name: str) -> dict:
    path = _path(own, name)
    if not path.exists():
        cands = [p for p in path.parent.glob("*.json") if p.stem.lower() == path.stem.lower()]
        if not cands:
            raise ErrorHome(f"I can't find the house \"{name}\".")
        path = cands[0]
    return json.loads(path.read_text(encoding="utf-8"))
