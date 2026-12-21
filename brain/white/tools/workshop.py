"""Electronics workshop: wiring guides, assembly validation and Arduino code."""

from ..circuits import GUIDES, MODELS, ErrorAssembly, finder, search_guide, generate_code, validate
from ..gaps import no_available
from .assembly import _part_generic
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
