"""Alerts with priority, silence and the bots' report.

- `alerts_summary`: alerts grouped by priority and whether there is silence.
- `silence_alerts`: temporary silence (urgent ones still come through).
- `bot_report`: what trading bots and other programs say when they leave their JSON in
  the agent's `DIR_EXTRA` folder.
"""

from __future__ import annotations

from ..alerts import group_up, text_groups
from ..undo import recipe
from ..gaps import no_available
from .base import Result, tool


def _hour(iso: str | None) -> str:
    return iso[11:16] if iso else "?"


@tool("alerts_summary",
             "Active alerts of the machines grouped by priority (urgent, important, informative) "
             "and whether the alerts are silenced.")
def alerts_summary(ctx, params) -> Result:
    listing = ctx.agents.alerts() if ctx.agents else []
    if ctx.fleet:
        listing += ctx.fleet.alerts(ctx.cfg.machines)
    groups = group_up(listing)
    silence = ctx.notifier.silence() if ctx.notifier else {"active": False}
    note = ""
    if silence["active"]:
        note = f"\n(Silenced until {_hour(silence['until'])}: only the urgent ones interrupt.)"
    if not groups:
        return Result("No alerts. Everything is fine." + note, {"alerts": groups, "silence": silence})
    account = {p: sum(g["priority"] == p for g in groups) for p in ("urgent", "important", "info")}
    header = ", ".join(f"{n} {p}{'s' if n != 1 else ''}" for p, n in account.items() if n)
    return Result(f"{header}:\n{text_groups(groups)}{note}", {"alerts": groups, "silence": silence})


@tool("silence_alerts",
             "Silences the alerts for some minutes (24 h at most). Urgent ones still come through. "
             "minutes=0 removes the silence.",
             parameters={"minutes": {"type": "integer", "description": "Minutes of silence; 0 to remove it"}},
             required=["minutes"], control=True)
def silence_alerts(ctx, params) -> Result:
    if not ctx.notifier:
        return no_available("alerts")
    try:
        minutes = int(params.get("minutes", 0))
    except (TypeError, ValueError):
        return Result("I don't understand how many minutes.", ok=False)
    before = ctx.notifier._silence_manual() or ""
    until = ctx.notifier.mute(minutes)
    silence = ctx.notifier.silence()
    # For "undo the last thing": the manual silence there was before.
    data = {"silence": silence,
             "undo": recipe("silence_previous", {"until": before},
                                f"silence {minutes} min" if minutes else "remove the silence")}
    if until:
        return Result(f"Alerts silenced until {_hour(until)}. I will still tell you the urgent ones.", data)
    if silence["active"]:
        return Result(f"Manual silence removed, but these are the quiet hours ({silence['band']}).",
                         data)
    return Result("Alerts are active again.", data)


def _operation(o: dict) -> str:
    portions = [str(o.get("hour", ""))[11:16] or "?", str(o.get("active", "?")), str(o.get("side", ""))]
    if o.get("result_pct") is not None:
        try:
            portions.append(f"{float(o['result_pct']):+.2f} %")
        except (TypeError, ValueError):
            pass
    return " ".join(p for p in portions if p)


def text_bot(machine: str, e: dict) -> str:
    """One line per bot: status, mode, assets, last operations and errors."""
    name = e.get("name", "program")
    cab = f"{name} ({machine}): {e.get('status', '?')}"
    if e.get("mode"):
        cab += f", mode {e['mode']}"
    lines = [cab]
    active = e.get("active")
    if isinstance(active, list) and active:
        lines.append("  Assets: " + ", ".join(map(str, active[:10])))
    ops = [o for o in e.get("latest_operaciones") or [] if isinstance(o, dict)]
    if ops:
        lines.append("  Last operations: " + "; ".join(_operation(o) for o in ops[-3:]))
    errors = e.get("errors")
    if isinstance(errors, list) and errors:
        last = errors[-1]
        text = last.get("message", "") if isinstance(last, dict) else str(last)
        lines.append(f"  Errors: {len(errors)} (last: {text[:160]})")
    else:
        lines.append("  No errors.")
    if e.get("age_s") is not None:
        try:
            lines.append(f"  Updated {float(e['age_s']) / 60:.0f} min ago.")
        except (TypeError, ValueError):
            pass
    return "\n".join(lines)


@tool("bot_report",
             "Report of the trading bots and other programs that send their status through the agent: "
             "status, mode, assets, last operations and errors.",
             parameters={"name": {"type": "string", "description": "Filter by name (optional)"}})
def bot_report(ctx, params) -> Result:
    if not ctx.agents:
        return no_available("agents")
    filter = (params.get("name") or "").strip().lower()
    bots = []
    for machine, d in sorted(ctx.agents.all_of().items()):
        for e in d["report"].get("extra") or []:
            if isinstance(e, dict) and (not filter or filter in str(e.get("name", "")).lower()):
                bots.append((machine, e))
    if not bots:
        return Result("No bot has sent me its status yet. It must leave its JSON in the "
                         "DIR_EXTRA folder of its machine's agent (see docs/agents.md).", {"bots": []})
    text = "\n".join(text_bot(eq, e) for eq, e in bots)
    return Result(text, {"bots": [{"machine": eq, **e} for eq, e in bots]})
