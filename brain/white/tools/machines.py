"""Status of the machines and turning on the PC.

The status is measured from the server by trying TCP ports (nothing to install on the
machines). If a machine has an agent, CPU, RAM, temperature, disks and alerts are added.
"""

import socket
from concurrent.futures import ThreadPoolExecutor

from ..agents import summary_short
from ..gaps import missing, no_available
from .base import Result, tool
from .fleet import _order


def answers(ip: str, ports: tuple[int, ...], wait: float = 1.0) -> bool:
    """True if the machine accepts a TCP connection on any of the ports."""
    for port in ports:
        try:
            with socket.create_connection((ip, port), timeout=wait):
                return True
        except OSError:
            continue
    return False


def measure(machines: dict, wait: float = 0.8) -> dict[str, bool]:
    """Tries every port of every machine at once: a machine that is off takes `wait`
    seconds at most, not one second per port."""
    if not machines:
        return {}
    pairs = [(n, ip, pt) for n, (ip, pts) in machines.items() for pt in pts]
    if not pairs:
        return {n: False for n in machines}
    with ThreadPoolExecutor(max_workers=min(32, len(pairs))) as pool:
        future_ones = [(n, pool.submit(answers, ip, (pt,), wait)) for n, ip, pt in pairs]
        status = {n: False for n in machines}
        for n, f in future_ones:
            status[n] = status[n] or f.result()
        return status


@tool("machines_status",
             "Says which machines at home are on (server, mini PCs, main PC) "
             "and, if they have an agent, their CPU, RAM, temperature, disks and alerts.")
def machines_status(ctx, params) -> Result:
    status = measure(ctx.cfg.machines)
    reports = ctx.agents.all_of() if ctx.agents else {}
    # An up-to-date agent also proves that the machine is on.
    for name, inf in reports.items():
        if inf["up_to_date"]:
            status[name] = True
    if not status:
        return Result("There are no machines configured.", {"machines": []})
    powered = [n for n, v in status.items() if v]
    off = [n for n, v in status.items() if not v]
    if not off:
        text = f"Everything is running: {', '.join(powered)}."
    elif not powered:
        text = f"None of them answers: {', '.join(off)}."
    else:
        text = f"On: {', '.join(powered)}. Off or not answering: {', '.join(off)}."

    lines, machines = [], []
    for n, v in status.items():
        eq = {"name": n, "ip": ctx.cfg.machines.get(n, ("",))[0], "online": v}
        inf = reports.get(n)
        if inf:
            eq.update(agent=summary_short(inf["report"]), up_to_date=inf["up_to_date"], alerts=inf["alerts"])
            lines += [f"{n}: {a['message']}" for a in inf["alerts"]]
        machines.append(eq)
    if lines:
        text += " Alerts: " + "; ".join(lines) + "."
    elif reports:
        text += " No alerts."
    return Result(text, {"machines": machines})


def _simulate_turn_on(ctx, params) -> Result:
    return Result(f"It would send the Wake-on-LAN magic packet to the MAC {ctx.cfg.pc_mac or '(not configured)'} "
                     "and wait for the PC to answer. Nothing was sent.", {"mac": ctx.cfg.pc_mac})


@tool("turn_on_pc", "Turns on the main PC with Wake-on-LAN.",
             confirm=True, control=True, simulate=_simulate_turn_on, irreversible=True,
             summary=lambda p: "Turn on the main PC (Wake-on-LAN)")
def turn_on_pc(ctx, params) -> Result:
    # Docker does not let broadcasts out to the LAN, so the magic packet is sent by the agent of
    # another machine that is always on.
    mac = (ctx.cfg.pc_mac or "").strip()
    if not mac:
        return missing("the main PC's MAC", "configuration",
                     "Set PC_MAC in the brain's .env (see docs/configuration.md).")
    if not getattr(ctx, "fleet", None):
        return no_available("fleet")
    p = {"machine": "pihole", "params": {"mac": mac}}
    # First the dry run (the agent sends nothing) and then the real packet.
    trial = _order(ctx, p, "turn_on_machine", True)
    if not trial.ok:
        return trial
    real = _order(ctx, p, "turn_on_machine", False)
    real.data = {**(real.data or {}), "mac": mac}
    return real
