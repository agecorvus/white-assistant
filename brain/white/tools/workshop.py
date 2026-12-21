"""Electronics workshop: wiring guides, assembly validation and Arduino code."""

from ..circuits import GUIDES, MODELS, ErrorAssembly, finder, search_guide, generate_code, validate
from ..gaps import no_available
from .base import Result, tool

KINDS = "catalog identifiers (look them up with catalog_parts): arduino_uno, arduino_nano, esp32, led, resistor, servo, hc_sr04..."


@tool(
    "connection_guide",
    "Shows in the 3D panel how to wire something (LED, servo, temperature sensor...). "
    "Returns only the list of connections; the panel does the animation.",
    parameters={"project": {"type": "string", "description": "What the user wants to connect"}},
    required=["project"],
)
def connection_guide(ctx, params) -> Result:
    name = search_guide(params["project"])
    if not name:
        available = ", ".join(g["title"] for g in GUIDES.values())
        return Result(f"I don't have a guide for that yet. I have: {available}.", ok=False)
    g = GUIDES[name]
    steps = " ".join(f"{i}) {p['text']}" for i, p in enumerate(g["steps"], 1))
    return Result(f"{g['title']}. {steps} I'll show you in the 3D workshop.",
                     {"guide": name, "title": g["title"]})


@tool(
    "validate_circuit",
    "Simulates an assembly: voltages (3.3 V versus 5 V), common GND, compatible pins, I2C, "
    'pin conflicts and current per pin and in total. Gives the verdict ("works", "works with warnings" '
    'or "does not work") and explains why.',
    parameters={
        "parts": {"type": "object", "description": "id -> kind, with " + KINDS,
                   "additionalProperties": {"type": "string"}},
        "wires": {"type": "array", "description": 'Pairs of pins "part.pin"',
                   "items": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 2}},
    },
    required=["parts", "wires"],
)
def validate_circuit(ctx, params) -> Result:
    try:
        r = validate(params["parts"], [tuple(c) for c in params["wires"]])
    except ErrorAssembly as exc:
        return Result(str(exc), ok=False)
    if not r["problems"]:
        return Result("Verdict: it works.", r)
    text = " ".join(f"[{p['level']}] {p['message']}" for p in r["problems"][:6])
    return Result(f"Verdict: {r['status']}. {text}", r)


@tool(
    "circuit_code",
    "Generates the Arduino code (.ino) of an assembly with the real pins of its wires: "
    "blinking LED, sweeping servo and a TMP36 printing the temperature. For Arduino Uno, Nano and ESP32.",
    parameters={
        "parts": {"type": "object", "description": "id -> kind, with " + KINDS,
                   "additionalProperties": {"type": "string"}},
        "wires": {"type": "array", "description": 'Pairs of pins "part.pin"',
                   "items": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 2}},
    },
    required=["parts", "wires"],
)
def circuit_code(ctx, params) -> Result:
    try:
        r = generate_code(params["parts"], [tuple(c) for c in params["wires"]])
    except ErrorAssembly as exc:
        return Result(str(exc), ok=False)
    notes = " ".join(r["notes"])
    return Result(f"Code for \"{r['board']}\" ready. {notes}".strip(), r)


@tool(
    "put_part",
    'Puts a part in the 3D workshop. Accepts the name ("an HC-SR04", "a servo") or what it has to '
    'do ("something to measure distance at 3.3 V"). If it does not recognise the name, it suggests the '
    "catalog parts that fit. Warns if the voltage does not match the boards of the assembly.",
    parameters={
        "part": {"type": "string", "description": "Name or purpose of the part, as the user says it"},
        "boards": {"type": "array", "items": {"type": "string"},
                   "description": "Kinds of board already in the assembly (optional)"},
    },
    required=["part"],
)
def put_part(ctx, params) -> Result:
    text = params["part"]
    boards = params.get("boards") or []
    kind = finder.by_name(text)
    if kind:
        m = MODELS[kind]
        alerts = finder.compatibility(kind, boards)
        return Result(" ".join([f"Placing {m.name} in the workshop.", *alerts]),
                         {"part": kind, "alerts": alerts, "sheet": finder.sheet_short(m)})
    alternatives = finder.by_function(text)
    voltage = finder.voltage_requested(text)
    if not alternatives and voltage:
        # Nothing at that voltage: say what there is at the other one, without placing it.
        other = finder.by_function(text, voltage=0)
        if other:
            names = "; ".join(f"{a['name']} (at {' or '.join(f'{v:g}' for v in a['voltage'])} V)" for a in other)
            return Result(f"I have nothing for that at {voltage:g} V. What I have: {names}. "
                             "You would need a level shifter.", {"alternatives": other})
    if not alternatives:
        # Outside the catalog: never rejected, a generic block with its name is placed.
        generic = _part_generic(ctx, text, text)
        if generic:
            m = MODELS[generic]
            return Result(f"Placing {m.name} as a generic block (no data sheet).",
                             {"part": generic, "alerts": [], "sheet": finder.sheet_short(m),
                              "generic": True})
        return Result("I could not create that part.", {"alternatives": []}, ok=False)
    names = "; ".join(f"{a['name']} ({a['function']})" for a in alternatives)
    if len(alternatives) == 1:
        a = alternatives[0]
        return Result(f"{a['name']} does that. Placing it in the workshop.",
                         {"part": a["kind"], "alerts": finder.compatibility(a["kind"], boards),
                          "sheet": a})
    return Result(f"For that I have: {names}. Tell me which one to place.", {"alternatives": alternatives})


@tool(
    "catalog_parts",
    "Lists the catalog parts (identifier, name, purpose and voltage). Use it to choose "
    "parts by purpose; it returns only identifiers, which are then passed to the other tools.",
    parameters={"category": {"type": "string",
                              "description": "board, actuator, sensor, screen, communication... (optional)"}},
)
def catalog_parts(ctx, params) -> Result:
    listing = finder.summary(params.get("category", ""))
    text = "; ".join(f"{p['kind']}: {p['function'] or p['name']}" for p in listing)
    return Result(text or "There are no parts in that category.", {"parts": listing})


PIN_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "description": "As printed on the board: VCC, GND, TRIG, SDA..."},
        "kind": {"type": "string", "enum": ["vcc", "gnd", "output_digital", "input_digital",
                                            "output_analog", "sda", "scl", "signal", "passive", "load"]},
        "range_of": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2,
                  "description": "vcc or input_digital: minimum and maximum voltage it accepts"},
        "volts": {"type": "number", "description": "output_digital: output level when it is not the one of VCC"},
    },
    "required": ["name", "kind"],
    "additionalProperties": False,
}


@tool(
    "save_part",
    "Adds to the catalog a part that is NOT there (check first with catalog_parts). Use its "
    "public data: printed pinout and datasheet. Always give the source (link to the datasheet "
    "or to the manufacturer's page). It enters as \"not verified\" and the simulator will not approve an "
    "assembly with it until the user verifies it. Do not invent pins: if in doubt, do not save it.",
    parameters={
        "kind": {"type": "string", "description": 'Lower-case identifier without spaces: "vl53l0x"'},
        "name": {"type": "string"},
        "category": {"type": "string", "enum": ["sensor", "actuator", "screen", "module", "communication"]},
        "function": {"type": "string", "description": "What it is for, in one sentence"},
        "voltage": {"type": "array", "items": {"type": "number"}, "description": "Working voltages: [3.3, 5]"},
        "consumption_ma": {"type": "number"},
        "alias": {"type": "array", "items": {"type": "string"}},
        "datasheet": {"type": "string"},
        "source": {"type": "string", "description": "Where the data comes from (mandatory)"},
        "license": {"type": "string"},
        "pins": {"type": "array", "items": PIN_SCHEMA, "minItems": 1},
    },
    required=["kind", "name", "category", "function", "source", "pins"],
    control=True,
)
def save_part(ctx, params) -> Result:
    if ctx.parts is None:
        return no_available("catalog")
    if params["kind"] in MODELS:
        return Result(f"\"{params['kind']}\" is already in the catalog; I won't replace it.", ok=False)
    try:
        from ..circuits import sheet_fresh
        model = sheet_fresh({**params, "verified": False})
        ctx.parts.save(model, "internet")
    except (TypeError, ValueError) as exc:
        return Result(f"I did not save it: {exc}", ok=False)
    return Result(f'I added {model.name} to the catalog as "not verified". Check its pins against the '
                     f'datasheet and say "verify the part {model.kind}" when it is right.',
                     {"part": model.kind, "sheet": finder.sheet_short(model), "fresh": True})


@tool(
    "verify_part",
    'Marks a "not verified" part as reviewed by the user. Asks for confirmation.',
    parameters={"kind": {"type": "string", "description": "Identifier of the part"}},
    required=["kind"],
    confirm=True,
    control=True,
    irreversible=True,
    summary=lambda p: f"approve the part \"{p.get('kind', '?')}\" (it becomes verified)",
)
def verify_part(ctx, params) -> Result:
    if ctx.parts is None:
        return no_available("catalog")
    try:
        m = ctx.parts.verify(params["kind"])
    except (KeyError, ValueError) as exc:
        return Result(str(exc).strip("'\""), ok=False)
    return Result(f"{m.name} is now verified: it counts towards approving an assembly.",
                     {"verified": m.kind})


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


def _part_generic(ctx, text: str, name: str):
    """Part that is not in the catalog: added as a generic block with its name.

    An assembly is never rejected because of the catalog; it stays "not verified"."""
    import re
    import unicodedata
    base = unicodedata.normalize("NFKD", name or text).encode("ascii", "ignore").decode().lower()
    kind = re.sub(r"[^a-z0-9]+", "_", base).strip("_")[:36] or "part"
    if not kind[0].isalpha():
        kind = "p_" + kind
    if kind in MODELS:
        return kind
    try:
        from ..circuits import sheet_fresh
        model = sheet_fresh({
            "kind": kind, "name": (name or text)[:40].strip().capitalize(), "category": "module",
            "function": text, "source": "generated by White for the simulation (no datasheet)",
            "pins": [{"name": "VCC", "kind": "vcc"}, {"name": "GND", "kind": "gnd"},
                      {"name": "IO", "kind": "signal"}],
            "verified": False})
        parts = getattr(ctx, "parts", None)
        if parts is not None:
            parts.save(model, "internet")
        else:
            from ..circuits.catalog import record
            record(model)
        return kind
    except (TypeError, ValueError, KeyError):
        return None


@tool(
    "simulate_assembly",
    "Assembles any device STEP BY STEP in the 3D workshop (an RC car, a robot, a weather "
    'station, a Flipper...). Always use it when asked to "build / assemble / simulate / show me how to build" '
    "something part by part. Think of the parts yourself (5 to 12, most important first) and, for each one, a "
    "short clear sentence about what it does and how it connects, which White says aloud while placing it. "
    "Use catalog parts (catalog_parts) or, if there are none, a description of their purpose.",
    parameters={
        "title": {"type": "string", "description": 'Name of the assembly, e.g. "RC car"'},
        "steps": {"type": "array", "description": "Steps in order", "items": {"type": "object", "properties": {
            "part": {"type": "string", "description": "EXACT catalog identifier (arduino_uno, motor_dc, l298n...) if you know it; otherwise its purpose in a few words (no wheels or anything that is not electronics)"},
            "name": {"type": "string", "description": 'What it is called in this explanation ("the right motor")'},
            "text": {"type": "string", "description": "What White says when placing it (1-2 sentences)"}},
            "required": ["part", "text"]}},
    },
    required=["title", "steps"],
)
def simulate_assembly(ctx, params) -> Result:
    steps, generic = [], []
    for p in (params.get("steps") or [])[:14]:
        text = str(p.get("part", "")).strip()
        kind = text if text in MODELS else finder.by_name(text)
        if not kind:
            alt = finder.by_function(text)
            kind = alt[0]["kind"] if alt else None
        if not kind:
            kind = _part_generic(ctx, text, str(p.get("name") or text))
            if kind:
                generic.append(MODELS[kind].name)
        if not kind:
            continue
        steps.append({"part": kind, "name": str(p.get("name") or MODELS[kind].name),
                      "text": str(p.get("text") or "")})
    if not steps:
        return Result("Give me at least one part to assemble.", {}, ok=False)
    return Result(f"Assembly \"{params.get('title', '')}\" ready: {len(steps)} parts.",
                     {"simulation": {"title": str(params.get("title", "Assembly")), "steps": steps},
                      "generic": generic})


@tool(
    "budget_assembly",
    "Works out what an assembly costs (shopping list with approximate prices) and what it draws: "
    "typical and peak consumption, and the battery life if a capacity (mAh) is given. Takes the parts by "
    "catalog name or identifier.",
    parameters={
        "parts": {"type": "array", "items": {"type": "string"},
                   "description": "Parts of the assembly (repeat them if there are several)"},
        "battery_mah": {"type": "number", "description": "Battery capacity in mAh (optional)"},
    },
    required=["parts"],
)
def budget_assembly(ctx, params) -> Result:
    from ..circuits.prices import price_of
    account: dict[str, int] = {}
    for text in params.get("parts") or []:
        kind = text if text in MODELS else finder.by_name(str(text))
        if not kind:
            kind = _part_generic(ctx, str(text), str(text))  # outside the catalog: generic block
        if kind:
            account[kind] = account.get(kind, 0) + 1
    if not account:
        return Result("There are no parts in that assembly.", ok=False)
    lines, total, without_price, typical, pico = [], 0.0, [], 0.0, 0.0
    for kind, n in account.items():
        m = MODELS[kind]
        p = price_of(kind)
        if p is None:
            without_price.append(m.name)
        else:
            total += p * n
        typical += (m.consumption_ma or 0) * n
        pico += (m.pico_ma or m.consumption_ma or 0) * n
        lines.append({"kind": kind, "name": m.name, "cantidad": n, "price": p})
    text = f"{sum(account.values())} parts, about ${total:.2f} in total. Typical consumption {typical:g} mA, peak {pico:g} mA."
    if without_price:
        text += f" No price for: {', '.join(without_price)}."
    hours = None
    bat = params.get("battery_mah")
    if bat and typical > 0:
        hours = round(float(bat) * 0.8 / typical, 1)  # 80% of the battery is usable
        text += f" With {float(bat):g} mAh it lasts about {hours:g} hours."
    return Result(text, {"purchase": lines, "total_eur": round(total, 2), "consumption_ma": typical,
                             "pico_ma": pico, "autonomia_h": hours})
