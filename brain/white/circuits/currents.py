"""Ohm's law and consumption: what each pin, board and power output supplies."""

from __future__ import annotations

from .catalog import MODELS
from .networks import Problem, _ohmios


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
