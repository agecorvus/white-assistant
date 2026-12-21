"""Devices of the home network, seen in the agents' ARP table.

- `network_devices`: who is connected; unknown ones first.
- `name_device`: names one and stops alerting about it. It only changes White's
  database (not the router or any machine), so it asks for no confirmation; it is not
  allowed in query mode.

The logic lives in `white/devices.py`.
"""

from __future__ import annotations

from ..devices import ErrorDevice
from ..undo import recipe
from ..gaps import no_available
from .base import Result, tool


def _disp(ctx):
    return getattr(ctx.agents, "devices", None) if ctx.agents else None


def _line(d: dict) -> str:
    name = d["name"] or ("random MAC, maybe a phone" if d["random"] else "no name")
    return f"{d['ip']} ({name}, {d['mac']})"


@tool("network_devices",
             "Devices connected to the home network (IP, MAC, name), seen passively in the "
             "agents' ARP table. Unknown ones first.")
def network_devices(ctx, params) -> Result:
    disp = _disp(ctx)
    if not disp:
        return no_available("devices")
    listing = disp.listing()
    training, end = disp.training()
    data = {"devices": listing, "training": training, "end_learning": end}
    if not listing:
        return Result("I have not seen any device yet. An agent with ARP=1 is needed "
                         "(ideally on the machine that acts as DNS server, which talks to almost all of them).", data)
    groups = {e: [d for d in listing if d["status"] == e] for e in ("unknown", "unreviewed", "known")}
    portions = [f"{len(listing)} devices on the network."]
    if groups["unknown"]:
        portions.append("Unknown: " + "; ".join(_line(d) for d in groups["unknown"]) + ".")
    if groups["unreviewed"]:
        portions.append(f"Unreviewed (from the initial inventory): {len(groups['unreviewed'])}.")
    if groups["known"]:
        portions.append("Known: " + ", ".join(d["name"] for d in groups["known"]) + ".")
    if training and end:
        portions.append(f"I am still learning until {end[5:7]}/{end[8:10]} at {end[11:16]}: no alerts until then.")
    portions.append("To remove an alert: \"the device 192.168.1.50 is Ana's phone\".")
    return Result(" ".join(portions), data)


@tool("name_device",
             "Marks a network device as known and names it, so that White stops alerting about it.",
             parameters={"device": {"type": "string", "description": "IP, MAC or current name"},
                         "name": {"type": "string", "description": "What it is: \"Ana's phone\", \"living room TV\""}},
             required=["device", "name"], control=True)
def name_device(ctx, params) -> Result:
    disp = _disp(ctx)
    if not disp:
        return no_available("devices")
    try:
        before = disp.search(params.get("device", ""))
        d = disp.know(params.get("device", ""), params.get("name", ""))
    except ErrorDevice as exc:
        return Result(str(exc), ok=False)
    previous = {"mac": before["mac"], "ip": before["ip"], "name": before["name"] or "",
              "known": before["status"] == "known"}
    return Result(f"Noted: {d['ip']} is \"{d['name']}\". No more alerts about it.", {
        "device": d,
        "undo": recipe("device_previous", previous, f"call {d['ip']} \"{d['name']}\"")})
