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

from dataclasses import asdict

from .catalog import MODELS, Pin
from .networks import ErrorAssembly, Problem, _networks, _ohmios
from .simulate import _simulate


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
