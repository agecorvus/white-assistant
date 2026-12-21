"""Parts catalogue stored in the server's database.

Table `parts`: one row per part with its data sheet as JSON. New parts (confirmed
by the user or brought from the internet) are saved once and used offline.

Origin of each part:
  seed      ships with White (`catalog.py`, `common_parts.py`...); the first load
            inserts them and updates them if they change in the code.
  user      added or confirmed by the user. The seed never overwrites it.
  internet  brought from the internet; "unverified" until confirmed.

Manual first load (not needed: it happens at start-up):

    python -m white.circuits.store --data /data
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import replace
from datetime import datetime
from pathlib import Path

# Careful: `from . import catalog` would give the package's catalog() function, not the module.
from .catalog import SEED_BASIC, Model, record
from .common_parts import PARTS_COMMON

ORIGINS = ("seed", "user", "internet")

# Pin types the validator understands (details in catalog.py).
KINDS_PIN = {"power", "gnd", "gpio", "vcc", "signal", "output_analog", "output_digital",
             "input_digital", "sda", "scl", "passive", "load"}
COLORS = {"sensor": "#2e7d5b", "actuator": "#8a4b2e", "screen": "#22313f", "module": "#3a6ea5",
           "communication": "#5b3a8a", "board": "#0f6e8c", "basic": "#777777"}
STEP = 0.254


def sheet_fresh(d: dict) -> Model:
    """Simple data sheet (as sent by Claude or the panel) -> Model ready for the workshop.

    Only identifier, name, pins (name and type) and source are needed. Without a
    size, colour or pin positions it is drawn as a box with the pins in a row along
    the front edge, like the common parts. It enters as "unverified" unless stated
    otherwise.
    """
    d = dict(d)
    pins = d.get("pins") or []
    if not isinstance(pins, list) or not pins:
        raise ValueError("The part needs at least one pin")
    names = set()
    for p in pins:
        if not isinstance(p, dict) or not p.get("name") or p.get("kind") not in KINDS_PIN:
            raise ValueError(f"Badly described pin: {p}. Valid types: {', '.join(sorted(KINDS_PIN))}")
        if p["name"] in names:
            raise ValueError(f"Repeated pin: {p['name']}")
        names.add(p["name"])
    n = len(pins)
    d.setdefault("category", "module")
    d.setdefault("verified", False)
    if not d.get("size"):
        d["size"] = (round(max(1.5, n * STEP * 1.5 + 0.4), 3), 0.3, 1.2)
    d.setdefault("color", COLORS.get(d["category"], "#3a6ea5"))
    if all(not p.get("x") and not p.get("z") for p in pins):
        background = float(d["size"][2])
        d["pins"] = [{**p, "x": round((i - (n - 1) / 2) * STEP * 1.5, 3), "z": round(background / 2 - 0.15, 3)}
                      for i, p in enumerate(pins)]
    if d.get("voltage"):
        d["voltage"] = tuple(float(v) for v in d["voltage"])
    return Model.since_dict(d)


def seed() -> list[Model]:
    """Parts that ship with White."""
    from dataclasses import replace
    from .prices import price_of
    return [m if m.price is not None else replace(m, price=price_of(m.kind))
            for m in list(SEED_BASIC) + list(PARTS_COMMON)]


class StoreParts:
    def __init__(self, db, clock=datetime.now):
        self.db = db
        self.clock = clock

    def _now(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    def load_seed(self) -> dict:
        """Inserts or updates the stock parts. Idempotent.

        Leaves alone the parts the user has added or changed (origin other than
        "seed"). Returns how many it inserted and updated.
        """
        new = updated = 0
        with self.db.cursor() as c:
            for m in seed():
                data = json.dumps(m.a_dict(), ensure_ascii=False, sort_keys=True)
                row = c.execute("SELECT origin, data FROM parts WHERE kind = ?", (m.kind,)).fetchone()
                if row is None:
                    c.execute(
                        "INSERT INTO parts (kind, name, category, verified, origin, data, created, updated) "
                        "VALUES (?, ?, ?, ?, 'seed', ?, ?, ?)",
                        (m.kind, m.name, m.category, int(m.verified), data, self._now(), self._now()))
                    new += 1
                elif row["origin"] == "seed" and row["data"] != data:
                    c.execute("UPDATE parts SET name = ?, category = ?, verified = ?, data = ?, "
                              "updated = ? WHERE kind = ?",
                              (m.name, m.category, int(m.verified), data, self._now(), m.kind))
                    updated += 1
        return {"new": new, "updated": updated}

    def all_of(self) -> list[dict]:
        """Table rows, with the data sheet already decoded."""
        with self.db.cursor() as c:
            rows = c.execute("SELECT * FROM parts ORDER BY category, name").fetchall()
        return [{**dict(f), "data": json.loads(f["data"]), "verified": bool(f["verified"])} for f in rows]

    def note_markdown(self) -> str:
        """The whole catalogue as an Obsidian note, to search it without opening the panel."""
        titles = {"board": "Boards", "basic": "Loose components", "sensor": "Sensors",
                   "actuator": "Actuadores", "screen": "Lights and screens", "module": "Modules",
                   "communication": "Communication"}
        rows = self.all_of()
        lines = ["---", "type: catalog", "generated_by: White", "---", "",
                  "# Workshop parts catalogue", "",
                  f"{len(rows)} parts. White rewrites this note at start-up: do not edit it by hand "
                  "(your changes would be lost). To add a part, tell White or use the panel.", "",
                  "Search them in the workshop by name, alias or purpose; it costs no AI.", ""]

        def cell(text) -> str:
            return str(text or "").replace("|", "/").replace("\n", " ")

        for cat, title in titles.items():
            group = [f for f in rows if f["category"] == cat]
            if not group:
                continue
            lines += [f"## {title} ({len(group)})", "",
                       "| Part | What it is for | Voltage | Consumption | Pins |", "|---|---|---|---|---|"]
            for f in group:
                d = f["data"]
                voltage = " / ".join(f"{v:g} V" for v in d.get("voltage") or ())
                consumption = f"{d['consumption_ma']:g} mA" if d.get("consumption_ma") is not None else ""
                pins = ", ".join(p["name"] for p in d.get("pins", ()))
                alert = "" if f["verified"] else " ⚠️ unverified"
                lines.append(f"| **{cell(f['name'])}**{alert}<br>`{f['kind']}` | {cell(d.get('function'))} "
                              f"| {voltage} | {consumption} | {cell(pins)} |")
            lines.append("")
        return "\n".join(lines)

    def save(self, model: Model, origin: str = "user") -> None:
        """Adds or replaces a part and registers it in memory."""
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", model.kind or ""):
            raise ValueError('The identifier must be lowercase, without spaces (for example "hc_sr04")')
        if not model.pins:
            raise ValueError("The part needs at least one pin")
        if origin not in ORIGINS:
            raise ValueError(f"Unknown origin: {origin}")
        if origin == "internet" and model.verified:
            raise ValueError('A part brought from the internet enters as "unverified" until you confirm it')
        if not model.source:
            raise ValueError("Every new part needs its source (link or document the data comes from)")
        record(model)  # raises ValueError if it tries to overwrite a core part without verification
        data = json.dumps(model.a_dict(), ensure_ascii=False, sort_keys=True)
        with self.db.cursor() as c:
            c.execute(
                "INSERT INTO parts (kind, name, category, verified, origin, data, created, updated) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(kind) DO UPDATE SET name = excluded.name, "
                "category = excluded.category, verified = excluded.verified, origin = excluded.origin, "
                "data = excluded.data, updated = excluded.updated",
                (model.kind, model.name, model.category, int(model.verified), origin, data,
                 self._now(), self._now()))

    def verify(self, kind: str) -> Model:
        """The user approves a part: it becomes verified and its origin "user"."""
        with self.db.cursor() as c:
            row = c.execute("SELECT data FROM parts WHERE kind = ?", (kind,)).fetchone()
        if row is None:
            raise KeyError(f'Part "{kind}" is not in the catalogue')
        model = replace(Model.since_dict(json.loads(row["data"])), verified=True)
        self.save(model, "user")
        return model

    def origin(self, kind: str) -> str | None:
        with self.db.cursor() as c:
            row = c.execute("SELECT origin FROM parts WHERE kind = ?", (kind,)).fetchone()
        return row["origin"] if row else None

    def apply(self) -> int:
        """Copies the database parts to the in-memory registry (MODELS)."""
        n = 0
        for row in self.all_of():
            try:
                record(Model.since_dict(row["data"]))
                n += 1
            except (TypeError, ValueError) as exc:  # a broken data sheet does not bring White down
                print(f"Part \"{row['kind']}\" ignored: {exc}")
        return n


def main() -> None:
    """First load (or reload) of the catalogue from the command line."""
    from ..db import BaseData

    ap = argparse.ArgumentParser(description="Fills White's parts catalogue")
    ap.add_argument("--data", type=Path, default=Path("/data"), help="White data folder")
    args = ap.parse_args()
    db = BaseData(args.data / "white.sqlite3")
    store = StoreParts(db)
    r = store.load_seed()
    print(f"Catalogue: {r['new']} new parts, {r['updated']} updated, "
          f"{len(store.all_of())} en total.")
    db.close()


if __name__ == "__main__":
    main()
