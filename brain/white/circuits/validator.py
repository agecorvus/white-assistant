"""Connection validator and simple simulator.

Receives the parts of the build and the wires (pairs of "part.pin" pins). Groups
the joined pins into "nets" (everything at the same potential) and checks each
net with simple rules and maths, without AI:

- voltages (3.3 V versus 5 V), short circuits and common GND;
- suitable pins: PWM, ADC, I2C, input-only and reserved board pins;
- conflicts: two parts on the same pin;
- current: Ohm's law for LEDs, what each load asks from its pin, the board total
  and what the parts draw from each 5V/3V3 output.

Each problem has a clear message about why it does not work and how to fix it,
plus the affected pins (the panel highlights those pins and their wires).

Levels: "error" (does not work or may break something), "warning" (works badly or
is risky) and "info" (useful, prevents nothing).

Verdict (`status`): "does not work" if there are errors; "works with warnings" if
there are warnings or an "unverified" part (then `ok` is False: the build is not
declared good); "works" if there is nothing.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .catalog import MODELS, Pin


@dataclass
class Problem:
    level: str           # error | warning | info
    message: str
    pins: list[str]


class ErrorAssembly(ValueError):
    """Part or pin that does not exist."""


def _ohmios(kind: str) -> float:
    """Resistor value if the part is one (extra "ohms"), otherwise 0."""
    return float(MODELS[kind].extra.get("ohmios", 0)) if kind in MODELS else 0.0


# Pin types of a part that carry a signal to or from the board.
OUTPUTS = ("output_digital", "output_analog")
INPUTS = ("signal", "input_digital", "load")


def _networks(wires: list[tuple[str, str]]) -> list[set[str]]:
    """Union of connected pins (simple union-find)."""
    parent: dict[str, str] = {}

    def root(p):
        parent.setdefault(p, p)
        while parent[p] != p:
            parent[p] = parent[parent[p]]
            p = parent[p]
        return p

    for a, b in wires:
        parent[root(a)] = root(b)
    groups: dict[str, set[str]] = {}
    for p in parent:
        groups.setdefault(root(p), set()).add(p)
    return list(groups.values())


def validate(parts: dict[str, str], wires: list[tuple[str, str]]) -> dict:
    """parts: {id: type}. wires: [("uno.D13", "led1.anode"), ...]."""
    # --- check that everything exists ---
    info: dict[str, tuple[str, Pin]] = {}  # "part.pin" -> (part id, Pin)
    for id_, kind in parts.items():
        if kind not in MODELS:
            raise ErrorAssembly(f"Unknown part: {kind}")
    for wire in wires:
        for tip_end in wire:
            id_, _, name = tip_end.partition(".")
            if id_ not in parts:
                raise ErrorAssembly(f'The wire uses part "{id_}", which is not in the build')
            pin = MODELS[parts[id_]].pin(name)
            if not pin:
                raise ErrorAssembly(f'{MODELS[parts[id_]].name} has no pin "{name}"')
            info[tip_end] = (id_, pin)

    problems: list[Problem] = []
    networks = _networks(wires)
    network_of = {p: i for i, network in enumerate(networks) for p in network}

    def name(p):  # "LED (led1).anode" for the messages
        id_, pin = info[p]
        return f'{MODELS[parts[id_]].name} "{id_}" pin {pin.name}'

    def logic(id_):
        return MODELS[parts[id_]].logic

    for network in networks:
        pins = sorted(network)
        sources = {info[p][1].volts for p in pins if info[p][1].kind == "power"}
        has_gnd = any(info[p][1].kind == "gnd" for p in pins)
        gpios = [p for p in pins if info[p][1].kind == "gpio"]

        # 1. Cortocircuitos.
        if len(sources) > 1:
            problems.append(Problem("error", "Short circuit: you have joined outputs of "
                + " y ".join(f"{v:g} V" for v in sorted(sources))
                + ". Each voltage must have its own wire.", pins))
        if sources and has_gnd:
            problems.append(Problem("error", f"Short circuit: {max(sources):g} V joined directly to GND. "
                "It can burn the board or the USB port.", pins))

        # 2. Excessive voltage on the pins of a 3.3 V board.
        if sources:
            v = max(sources)
            for g in gpios:
                lg = logic(info[g][0])
                if lg and v > lg:
                    problems.append(Problem("error", f"{name(g)} works at {lg:g} V and receives {v:g} V. "
                        "It may be damaged: use 3V3 or a voltage divider.", [g]))

        # 3. Mixing 5 V and 3.3 V logic on the same signal.
        logic_levels = {logic(info[g][0]) for g in gpios}
        if len(logic_levels) > 1:
            problems.append(Problem("alert", "This signal joins 5 V and 3.3 V pins. If the 5 V one drives it, "
                "it can damage the 3.3 V one: use a level shifter.", gpios))
        outputs = [g for g in gpios if not info[g][1].only_input]
        if len(outputs) > 1 and len({info[g][0] for g in outputs}) == 1:
            problems.append(Problem("alert", "Two pins of the same board are joined. If both are "
                "outputs and one is high and the other low, that is a short circuit.", outputs))

    # 4. Rules per part (power, GND, signals, LED).
    for id_, kind in parts.items():
        model = MODELS[kind]
        if model.logic:
            continue  # boards are checked per net
        connected = {pin.name: f"{id_}.{pin.name}" for pin in model.pins if f"{id_}.{pin.name}" in info}
        if kind == "protoboard":
            continue
        if not connected:
            problems.append(Problem("alert", f'{model.name} "{id_}" has no wires.', []))
            continue

        def network_pins(name_pin):
            p = connected.get(name_pin)
            return networks[network_of[p]] if p else set()

        for pin in model.pins:
            p = f"{id_}.{pin.name}"
            network = network_pins(pin.name)
            if pin.kind == "gnd" and not any(info[q][1].kind == "gnd" for q in network):
                problems.append(Problem("error", f'{model.name} "{id_}": GND is not connected. '
                    "Without a common ground the circuit does not close.", [p]))
            if pin.kind == "vcc":
                volt = [info[q][1].volts for q in network if info[q][1].kind == "power"]
                if not volt:
                    problems.append(Problem("error", f'{model.name} "{id_}": pin {pin.name} gets no '
                        "power. Take it to 5V or 3V3.", [p]))
                elif pin.range_of and not (pin.range_of[0] <= max(volt) <= pin.range_of[1]):
                    level = "alert" if max(volt) < pin.range_of[0] else "error"
                    problems.append(Problem(level, f'{model.name} "{id_}" needs between {pin.range_of[0]:g} and '
                        f"{pin.range_of[1]:g} V y recibe {max(volt):g} V.", [p]))
            if pin.kind == "signal":
                gp = [q for q in network if info[q][1].kind == "gpio"]
                if not gp:
                    problems.append(Problem("error", f'{model.name} "{id_}": the signal does not go to any '
                        "board pin.", [p]))
                elif all(info[q][1].only_input for q in gp):
                    problems.append(Problem("error", f'{model.name} "{id_}": {info[gp[0]][1].name} is '
                        "input-only and cannot drive the signal. Use another pin.", [p] + gp))
                elif not any(info[q][1].pwm for q in gp):
                    problems.append(Problem("alert", f'{model.name} "{id_}": the signal goes to a pin without PWM. '
                        "On the Arduino Uno use 3, 5, 6, 9, 10 or 11.", [p]))
            if pin.kind == "output_analog":
                gp = [q for q in network if info[q][1].kind == "gpio"]
                if gp and not any(info[q][1].adc for q in gp):
                    problems.append(Problem("error", f'{model.name} "{id_}" gives an analog signal and the chosen '
                        "pin cannot read it. Use A0–A5 (Uno) or GPIO32–39 (ESP32).", [p] + gp))
                elif any(info[q][1].adc2 for q in gp):
                    problems.append(Problem("alert", f'{model.name} "{id_}" goes to an ADC2 pin of the ESP32: '
                        "it cannot be read while wifi is on. Better GPIO32–35.", [p]))

        if kind == "led":
            everything = network_pins("anode") | network_pins("cathode")
            if not any(_ohmios(parts[info[q][0]]) for q in everything):
                problems.append(Problem("alert", f'LED "{id_}" has no series resistor: it will burn out or strain the '
                    "pin. Add a 220 Ω one.", list(connected.values())))
            def a_through(network):
                """The net plus whatever is on the other side of its resistors."""
                total = set(network)
                for q in network:
                    rid, rpin = info[q][0], info[q][1].name
                    if _ohmios(parts[rid]):
                        other = f"{rid}.{'b' if rpin == 'a' else 'a'}"
                        if other in network_of:
                            total |= networks[network_of[other]]
                return total

            an, ca = a_through(network_pins("anode")), a_through(network_pins("cathode"))
            if any(info[q][1].kind == "gnd" for q in an) and any(info[q][1].kind in ("gpio", "power") for q in ca):
                problems.append(Problem("error", f'LED "{id_}" is backwards: the long leg (anode) goes towards the '
                    "signal and the short one (cathode) towards GND.", list(connected.values())))

    # 5. Common GND between boards. It only matters if a net joins pins of two different boards.
    boards = [i for i, t in parts.items() if MODELS[t].logic]
    linked = any(len({info[p][0] for p in network if info[p][0] in boards}) > 1 for network in networks)
    if len(boards) > 1 and linked:
        gnd_by_board = [
            {network_of[f"{i}.{p.name}"] for p in MODELS[parts[i]].pins
             if p.kind == "gnd" and f"{i}.{p.name}" in info}
            for i in boards
        ]
        if not set.intersection(*gnd_by_board):
            problems.append(Problem("error", "There are several boards without a common GND. Join their GNDs with a wire or "
                "the signals between them will have no reference.", []))

    # 6. Digital signals, I2C, conflicts, reserved pins and currents.
    currents = _simulate(parts, info, networks, network_of, problems, name)

    # 7. "Unverified" parts: the build is not declared good.
    without_verify = sorted({MODELS[t].name for t in parts.values() if not MODELS[t].verified})
    for n in without_verify:
        problems.append(Problem("alert", f'{n} is "unverified": its data has not been checked against '
            "the manufacturer, so I cannot declare the build good. Check its data sheet.", []))

    errors = sum(p.level == "error" for p in problems)
    alerts = sum(p.level == "alert" for p in problems)
    if errors:
        status = "does not work"
    elif alerts:
        status = "works with warnings"
    else:
        status = "works"
    return {
        "ok": errors == 0 and not without_verify,
        "status": status,
        "verified": not without_verify,
        "errors": errors,
        "alerts": alerts,
        "problems": [asdict(p) for p in problems],
        "currents": currents,
        "networks": [sorted(r) for r in networks],
    }


def _simulate(parts, info, networks, network_of, problems, name) -> list[dict]:
    """Checks that depend on which part drives each pin and how much current flows."""
    def model_of(ref):
        return MODELS[parts[info[ref][0]]]

    def is_board(ref):
        return bool(model_of(ref).logic)

    def network(ref):
        return networks[network_of[ref]] if ref in network_of else set()

    def gpios(refs):
        return sorted(q for q in refs if info[q][1].kind == "gpio")

    def voltage_vcc(id_):
        """Voltage received by a part's vcc (the highest in its net), or None."""
        for pin in MODELS[parts[id_]].pins:
            ref = f"{id_}.{pin.name}"
            if pin.kind == "vcc" and ref in info:
                v = [info[q][1].volts for q in network(ref) if info[q][1].kind == "power"]
                if v:
                    return max(v)
        return None

    # --- conflicts: two parts on the same board pin ---
    for r in networks:
        if not gpios(r):
            continue
        parts_output = {info[q][0] for q in r if info[q][1].kind in OUTPUTS and not is_board(q)}
        parts_signal = {info[q][0] for q in r
                        if info[q][1].kind in OUTPUTS + INPUTS and not is_board(q)}
        refs = sorted(q for q in r if not is_board(q) and info[q][1].kind in OUTPUTS + INPUTS)
        if len(parts_output) > 1:
            problems.append(Problem("error", "Two parts send their signal to the same pin ("
                + ", ".join(sorted(parts_output)) + "): they clash. Each one needs its own pin.",
                refs + gpios(r)))
        elif len(parts_signal) > 1:
            problems.append(Problem("alert", "Several parts share the same pin ("
                + ", ".join(sorted(parts_signal)) + "). Unless it is on purpose, give each one its own pin.",
                refs + gpios(r)))

        # --- reserved board pins ---
        busy = any(not is_board(q) for q in r)
        for g in gpios(r):
            if busy and info[g][1].reserved:
                problems.append(Problem("alert", f"{name(g)}: {info[g][1].reserved}. Better use another one.", [g]))

    # --- signal pins of each part ---
    for ref, (id_, pin) in info.items():
        if is_board(ref) or pin.kind not in ("output_digital", "input_digital", "sda", "scl", "load"):
            continue
        m = model_of(ref)
        who = f'{m.name} "{id_}"'
        gp = gpios(network(ref))
        if pin.kind == "load":
            continue  # checked with the currents
        if not gp:
            problems.append(Problem("error", f"{who}: pin {pin.name} does not go to any board pin.", [ref]))
            continue
        logic = max(MODELS[parts[info[g][0]]].logic or 0 for g in gp)
        if pin.kind == "output_digital":
            level = pin.volts or voltage_vcc(id_)
            if level and level > logic + 0.3:
                problems.append(Problem("error", f"{who}: its pin {pin.name} gives {level:g} V and the board works "
                    f"at {logic:g} V. Add a voltage divider (for example 1 kΩ and 2 kΩ) or a level shifter.",
                    [ref] + gp))
        elif pin.kind == "input_digital":
            if all(info[g][1].only_input for g in gp):
                problems.append(Problem("error", f"{who}: {info[gp[0]][1].name} is input-only and "
                    f"cannot send the signal to {pin.name}. Use another pin.", [ref] + gp))
            elif pin.range_of and logic > pin.range_of[1]:
                problems.append(Problem("alert", f"{who}: its pin {pin.name} accepts at most "
                    f"{pin.range_of[1]:g} V and the board sends {logic:g} V. Add a voltage divider.", [ref] + gp))
            elif pin.range_of and logic < pin.range_of[0]:
                problems.append(Problem("alert", f"{who}: with {logic:g} V the board may not reach the high "
                    f"level of {pin.name} ({pin.range_of[0]:g} V). It may fail now and then.", [ref] + gp))
        else:  # I2C
            bus = pin.kind
            good = [g for g in gp if info[g][1].i2c == bus]
            if not good:
                board = MODELS[parts[info[gp[0]][0]]]
                fixed_ones = [p.name for p in board.pins if p.i2c == bus]
                if board.extra.get("i2c_fixed", True):
                    problems.append(Problem("error", f"{who}: {bus.upper()} must go to the I2C pin of "
                        f"{board.name} ({', '.join(fixed_ones) or 'it has none'}).", [ref] + gp))
                else:
                    problems.append(Problem("info", f"{who}: {bus.upper()} is not on the default I2C pin "
                        f"({', '.join(fixed_ones)}). It works if you give the pins in Wire.begin(SDA, SCL).", [ref] + gp))
            v = voltage_vcc(id_)
            if v and v > logic + 0.3:
                problems.append(Problem("alert", f"{who} runs at {v:g} V and so does its I2C bus: the board works "
                    f"at {logic:g} V. Power it at {logic:g} V if it accepts that, or use a level shifter.", [ref] + gp))

    return _currents(parts, info, networks, network_of, problems, name, voltage_vcc)


def _currents(parts, info, networks, network_of, problems, name, voltage_vcc) -> list[dict]:
    """Ohm's law and consumption: per pin, per board and per power output."""
    def network(ref):
        return networks[network_of[ref]] if ref in network_of else set()

    by_pin: dict[str, float] = {}       # "uno.D13" -> mA supplied by that pin (gpio or power)
    pico_pin: dict[str, float] = {}

    def add_up(ref, ma, pico=None):
        by_pin[ref] = by_pin.get(ref, 0) + ma
        pico_pin[ref] = pico_pin.get(ref, 0) + (pico if pico is not None else ma)

    def source(refs):
        """Board pin that feeds that net: (ref, voltage) or None. Prefers 5V/3V3 over a gpio."""
        pot = [q for q in refs if info[q][1].kind == "power"]
        if pot:
            q = pot[0]
            return q, info[q][1].volts
        gp = [q for q in refs if info[q][1].kind == "gpio" and not info[q][1].only_input]
        if gp:
            q = sorted(gp)[0]
            return q, MODELS[parts[info[q][0]]].logic
        return None

    for id_, kind in parts.items():
        m = MODELS[kind]
        if m.logic or kind == "protoboard":
            continue
        # LED: I = (V − Vf) / R, looking through its resistor.
        if "vf" in m.extra:
            an = f"{id_}.anode"
            if an not in info:
                continue
            r_total, side = 0.0, set(network(an))
            for q in list(side):
                rid, _, rpin = q.partition(".")
                if _ohmios(parts[rid]):
                    other = f"{rid}.{'b' if rpin == 'a' else 'a'}"
                    r_total += _ohmios(parts[rid])
                    side |= network(other)
            f = source(side)
            cat_ = f"{id_}.cathode"
            closes = cat_ in info and any(info[q][1].kind in ("gnd", "gpio") for q in network(cat_) | _a_through_r(parts, network, cat_))
            if f and closes and r_total:
                ma = max(0.0, (f[1] - m.extra["vf"]) / r_total * 1000)
                add_up(f[0], ma)
                if ma > m.extra.get("ma_max", 20):
                    problems.append(Problem("alert", f'LED "{id_}": it gets {ma:.0f} mA and tolerates '
                        f"{m.extra.get('ma_max', 20)} mA. Use a larger resistor.", [an]))
            continue
        # Loads that draw from the pin itself (buzzer, motor).
        for pin in m.pins:
            ref = f"{id_}.{pin.name}"
            if pin.kind == "load":
                f = source(network(ref)) if ref in info else None
                if not f:
                    problems.append(Problem("error", f'{m.name} "{id_}": pin {pin.name} receives nothing. '
                        "Take it to a board pin or to 5V.", [ref] if ref in info else []))
                else:
                    add_up(f[0], m.extra.get("loading_ma", m.consumption_ma or 0), m.pico_ma)
        # Consumption of the part through its vcc.
        if any(p.kind == "vcc" for p in m.pins) and m.consumption_ma:
            for pin in m.pins:
                ref = f"{id_}.{pin.name}"
                if pin.kind == "vcc" and ref in info:
                    pot = [q for q in network(ref) if info[q][1].kind == "power"]
                    if pot:
                        add_up(sorted(pot)[0], m.consumption_ma, m.pico_ma)
                    break

    output = []
    total_board: dict[str, float] = {}
    for ref, ma in sorted(by_pin.items()):
        id_, pin = info[ref]
        board = MODELS[parts[id_]]
        ex = board.extra
        if pin.kind == "gpio":
            limit, maximum = ex.get("ma_pin", 20), ex.get("ma_pin_max", 40)
            total_board[id_] = total_board.get(id_, 0) + ma
            if ma > maximum:
                problems.append(Problem("error", f"{name(ref)} would have to supply {ma:.0f} mA and tolerates at most "
                    f"{maximum} mA: it can burn out. Use a transistor, a driver or a relay.", [ref]))
            elif ma > limit:
                problems.append(Problem("alert", f"{name(ref)} supplies {ma:.0f} mA, above the recommended {limit} mA. "
                    "It works, but it heats the chip: better with a transistor.", [ref]))
        else:
            limit = ex.get("ma_power", {}).get(pin.name)
            if limit and ma > limit:
                problems.append(Problem("error", f"The parts connected to {name(ref)} ask for {ma:.0f} mA and it supplies "
                    f"about {limit} mA. Use an external supply (with common GND).", [ref]))
            elif limit and pico_pin[ref] > limit:
                problems.append(Problem("info", f"When starting, what is connected to {name(ref)} may ask for up to "
                    f"{pico_pin[ref]:.0f} mA (it supplies about {limit} mA). If the board restarts, use a supply "
                    "externa.", [ref]))
        output.append({"pin": ref, "ma": round(ma, 1), "pico_ma": round(pico_pin[ref], 1), "limit": limit})
    for id_, ma in total_board.items():
        cap = MODELS[parts[id_]].extra.get("ma_total")
        if cap and ma > cap:
            problems.append(Problem("error", f'Across all its pins, "{id_}" would have to supply {ma:.0f} mA and the '
                f"chip aguanta {cap} mA en total.", []))
    return output


def _a_through_r(parts, network, ref) -> set[str]:
    """What is on the other side of the resistors of `ref`'s net."""
    total = set()
    for q in network(ref):
        rid, _, rpin = q.partition(".")
        if _ohmios(parts[rid]):
            total |= network(f"{rid}.{'b' if rpin == 'a' else 'a'}")
    return total
