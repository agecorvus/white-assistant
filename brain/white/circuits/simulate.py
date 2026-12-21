"""Checks that depend on which part drives each pin."""

from __future__ import annotations

from .catalog import MODELS
from .currents import _currents
from .networks import INPUTS, OUTPUTS, Problem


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
