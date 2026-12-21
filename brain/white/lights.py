"""Traffic lights for the panel: one card per machine in green, amber or red.

Green: all good. Amber: warning (disk at 80%, high temperature, slow service or
missed heartbeats). Red: failure (service down, no connection, disk at 90%).
Colour never goes alone: every state has an icon and a text.
"""

from __future__ import annotations

from .agents import TEMP_ALERT, TEMP_SEVERE, _listing, _num, summary_short

DISK_AMBER = 80.0   # % used
DISK_RED_COLOR = 90.0

TEXT = {"green": "All good", "amber": "Alert", "red": "Failure"}
ICON = {"green": "✔", "amber": "▲", "red": "✖"}
COMMAND = {"green": 0, "amber": 1, "red": 2}


def _worst(a: str, b: str) -> str:
    return a if COMMAND[a] >= COMMAND[b] else b


def evaluate(online: bool, agent: dict | None) -> tuple[str, list[str]]:
    """Returns (status, reasons) for a machine from its ping and its latest report."""
    status, reasons = "green", []

    def mark(new: str, reason: str):
        nonlocal status
        status = _worst(status, new)
        reasons.append(reason)

    if agent is None:
        if not online:
            mark("red", "Not answering, and it has no agent")
        return status, reasons
    if not agent["up_to_date"]:
        mark("red", "No connection to its agent")
    elif agent.get("pulses_lost"):
        mark("amber", f"{agent['pulses_lost']} missed heartbeat(s)")
    inf = agent.get("report") or {}
    for d in _listing(inf.get("disks")):
        pct = _num(d.get("usage_pct"))
        if pct is None:
            continue
        if pct >= DISK_RED_COLOR:
            mark("red", f"Disk {d.get('point', '?')} at {pct:.0f}%")
        elif pct >= DISK_AMBER:
            mark("amber", f"Disk {d.get('point', '?')} at {pct:.0f}%")
    temp = _num(inf.get("temperature_c"))
    if temp is not None and temp >= TEMP_SEVERE:
        mark("red", f"Very high temperature: {temp:.0f} °C")
    elif temp is not None and temp >= TEMP_ALERT:
        mark("amber", f"High temperature: {temp:.0f} °C")
    # Alerts from the agent itself (services down, containers, RAM...): error = red, warning =
    # amber.
    if agent["up_to_date"]:
        for a in agent.get("alerts", []):
            mark("red" if a.get("level") == "error" else "amber", a.get("message", "Alert"))
    return status, list(dict.fromkeys(reasons))


def cards(machines: dict, powered: dict[str, bool], reports: dict, log) -> list[dict]:
    """One card per configured machine (and per reporting agent), with its latest actions."""
    names = list(dict.fromkeys([*machines, *reports]))
    res = []
    for n in names:
        ag = reports.get(n)
        on = powered.get(n, False) or bool(ag and ag["up_to_date"])
        status, reasons = evaluate(on, ag)
        inf = (ag or {}).get("report") or {}
        res.append({
            "name": n, "ip": machines.get(n, ("",))[0], "online": on,
            "status": status, "text": TEXT[status], "icon": ICON[status], "reasons": reasons,
            "metrics": summary_short(inf),
            "last_pulse": (ag or {}).get("ts"),
            "actions": [{"ts": a["ts"], "action": a["action"], "result": str(a["result"] or "")[:120], "ok": a["ok"]}
                         for a in log.search(5, text=n)] if log else [],
        })
    res.sort(key=lambda t: -COMMAND[t["status"]])
    return res


def demo() -> list[dict]:
    """Simulated data with the three states, to see the panel without real machines."""
    base = {"online": True, "ip": "", "last_pulse": None, "actions": []}
    return [
        {**base, "name": "pihole (simulated)", "status": "red", "text": TEXT["red"], "icon": ICON["red"],
         "reasons": ["No connection to its agent", "Disk / at 93%"],
         "metrics": {"cpu_pct": None, "ram_pct": None, "temp_c": None, "disk_max_pct": 93},
         "actions": [{"ts": "2026-01-01T08:00:00", "action": "reconectar_agent", "result": "simulated", "ok": True}]},
        {**base, "name": "minipc (simulated)", "status": "amber", "text": TEXT["amber"], "icon": ICON["amber"],
         "reasons": ["High temperature: 78 °C"],
         "metrics": {"cpu_pct": 41, "ram_pct": 60, "temp_c": 78, "disk_max_pct": 50}},
        {**base, "name": "server (simulated)", "status": "green", "text": TEXT["green"], "icon": ICON["green"],
         "reasons": [], "metrics": {"cpu_pct": 12, "ram_pct": 55, "temp_c": 48, "disk_max_pct": 42}},
    ]
