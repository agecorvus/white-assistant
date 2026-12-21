"""Tasks for the machines' agents and network map.

- `ask_agent`: read-only actions (status of a service, disks, containers, ping...).
  No confirmation.
- `dry_run_agent_task`: dry run of any action; the agent says what it would do without
  changing anything. Mandatory before an action that changes something or goes to
  several machines.
- `run_agent_task`: the real action. Asks for confirmation.
- `agent_terminal`: free command, only on machines with the terminal authorised. Asks
  for confirmation every time.
- `network_map`: known machines, agents, new ones and missing ones.

The list of actions and the checks live in `white/fleet.py`.
"""

from __future__ import annotations

from ..fleet import ACTIONS, MACHINE_FREE, FREE_PC, ALL_OF, ErrorTask, describe
from ..gaps import no_available
from .base import Result, tool

_READING = [n for n, a in ACTIONS.items() if not a.destructive]
_CHANGE = [n for n, a in ACTIONS.items() if a.destructive and not a.terminal]

_P_MACHINE = {"type": "string", "description": f'Name of the machine (as in the panel) or "{ALL_OF}"'}
_P_PARAMS = {"type": "object", "description": "Parameters of the action: service, container, app, host, "
             "package (search/install/uninstall_package) or system (windows|fedora, for change_system)"}


def _text_task(t: dict) -> str:
    what = describe(t["action"], t["params"])
    mode = " (dry run)" if t["trial"] else ""
    if t["status"] == "done":
        return f"{t['machine']} · {what}{mode}: {t['output'] or 'fact'}"
    if t["status"] == "failed":
        return f"{t['machine']} · {what}{mode} FAILED: {t['output'] or 'no detail'}"
    if t["status"] == "expired":
        return (f"{t['machine']} · {what}{mode}: the agent does not answer (I won't retry it). "
                'Is the machine on and its agent running? Check whether the alerts say "No news from the agent"')
    return f"{t['machine']} · {what}{mode}: assigned (no. {t['id']}); the agent collects it on its next round"


def _previous(action_fixed: str | None = None):
    """Checks the task before asking for confirmation (see Tool.previous)."""
    def previous(white, params: dict) -> str | None:
        if not white.fleet:
            return no_available("fleet").text
        if action_fixed == "terminal":
            if params.get("machine", "").strip().lower() == ALL_OF:
                return "The terminal goes machine by machine, never all at once."
            return white.fleet.check(params.get("machine", ""), "terminal", {"command": params.get("command", "")}, False)
        action = params.get("action", "")
        if ACTIONS.get(action) and ACTIONS[action].terminal:
            return "For the terminal use agent_terminal."
        return white.fleet.check(params.get("machine", ""), action, params.get("params") or {}, False)
    return previous


def _order(ctx, params: dict, action: str, trial: bool) -> Result:
    if not ctx.fleet:
        return no_available("fleet")
    try:
        ids = ctx.fleet.order(params.get("machine", ""), action, params.get("params") or {},
                                 trial, ctx.who, ctx.channel)
    except ErrorTask as exc:
        return Result(str(exc), ok=False)
    tasks = ctx.fleet.wait_for(ids)
    text = "\n".join(_text_task(t) for t in tasks)
    ok = all(t["status"] in ("done", "pending", "delivered") for t in tasks)
    if trial and all(t["status"] == "done" for t in tasks):
        text += "\nDry run successful. If it looks right, ask me for the real one within 30 minutes."
    return Result(text, {"tasks": tasks}, ok=ok)


@tool("ask_agent",
             "Asks a machine's agent for a read-only piece of data: " + ", ".join(_READING) + ". "
             'Action parameters go in "params" (e.g. {\"service\": \"smbd\"}).',
             parameters={"machine": _P_MACHINE, "action": {"type": "string", "enum": _READING}, "params": _P_PARAMS},
             required=["machine", "action"], control=True)
def ask_agent(ctx, params) -> Result:
    if params.get("action") not in _READING:
        return Result("That action changes something: use dry_run_agent_task first.", ok=False)
    return _order(ctx, params, params["action"], trial=False)


@tool("tidy_pc",
             'Does right away, without asking for a "yes" (authorised by the user), on THEIR PC: ' + ", ".join(sorted(FREE_PC)) + ". "
             "To install use package (winget); to open an app, url or chrome, the action's parameters.",
             parameters={"action": {"type": "string", "enum": sorted(FREE_PC)}, "params": _P_PARAMS},
             required=["action"], control=True, irreversible=True)
def tidy_pc(ctx, params) -> Result:
    if params.get("action") not in FREE_PC:
        return Result("That action is not released for the PC.", ok=False)
    return _order(ctx, {**params, "machine": MACHINE_FREE}, params["action"], trial=False)


@tool("dry_run_agent_task",
             "Dry run: the agent says what it would do and how things are now, without changing anything. "
             "Mandatory before " + ", ".join(_CHANGE) + ' or any action for "all".',
             parameters={"machine": _P_MACHINE, "action": {"type": "string", "enum": _READING + _CHANGE},
                         "params": _P_PARAMS},
             required=["machine", "action"], control=True)
def dry_run_agent_task(ctx, params) -> Result:
    return _order(ctx, params, params.get("action", ""), trial=True)


@tool("run_agent_task",
             "Really runs on a machine an action that changes something (" + ", ".join(_CHANGE) + "). "
             "Needs a recent successful dry run and the user's confirmation.",
             parameters={"machine": _P_MACHINE, "action": {"type": "string", "enum": _CHANGE + _READING},
                         "params": _P_PARAMS},
             required=["machine", "action"], confirm=True, control=True, previous=_previous(), irreversible=True,
             summary=lambda p: f"{describe(p.get('action', '?'), p.get('params') or {})} en {p.get('machine', '?')}")
def run_agent_task(ctx, params) -> Result:
    if ACTIONS.get(params.get("action", ""), None) and ACTIONS[params["action"]].terminal:
        return Result("For the terminal use agent_terminal.", ok=False)
    return _order(ctx, params, params.get("action", ""), trial=False)


def _simulate_terminal(ctx, params) -> Result:
    return Result(f"It would send to the terminal of {params.get('machine', '?')} the command \"{params.get('command', '')}\". "
                     "The terminal has no simulation on the machine itself, so nothing was sent.")


@tool("agent_terminal",
             "Runs a one-line command in a machine's terminal. It only works if the user "
             "authorised that machine's terminal in the panel. Asks for confirmation every time.",
             parameters={"machine": {"type": "string", "description": "Name of the machine"},
                         "command": {"type": "string", "description": "Single-line command"}},
             required=["machine", "command"], confirm=True, control=True, previous=_previous("terminal"),
             simulate=_simulate_terminal, irreversible=True,
             summary=lambda p: f"Run in the terminal of {p.get('machine', '?')}: \"{p.get('command', '')}\"")
def agent_terminal(ctx, params) -> Result:
    if params.get("machine", "").strip().lower() == ALL_OF:
        return Result("The terminal goes machine by machine, never all at once.", ok=False)
    return _order(ctx, {"machine": params.get("machine", ""), "params": {"command": params.get("command", "")}},
                     "terminal", trial=False)


@tool("network_map",
             "Map of the home network: known machines, registered agents (system and actions they "
             "allow), new machines and the ones that stopped answering.")
def network_map(ctx, params) -> Result:
    if not ctx.fleet:
        return no_available("fleet")
    reports = ctx.agents.all_of() if ctx.agents else {}
    nodes = ctx.fleet.mapping(ctx.cfg.machines, reports)
    if not nodes:
        return Result("I don't know any machine yet.", {"mapping": []})
    with_agent = [n["name"] for n in nodes if n["agent"]]
    without_agent = [n["name"] for n in nodes if not n["agent"]]
    portions = [f"{len(nodes)} machines."]
    if with_agent:
        portions.append("With an agent: " + ", ".join(with_agent) + ".")
    if without_agent:
        portions.append("Without an agent: " + ", ".join(without_agent) + ".")
    new_items = [n["name"] for n in nodes if n["new"]]
    silent = [n["name"] for n in nodes if n["vanished"]]
    if new_items:
        portions.append("New (not in MACHINES): " + ", ".join(new_items) + ".")
    if silent:
        portions.append("No news from: " + ", ".join(silent) + ".")
    return Result(" ".join(portions), {"mapping": nodes})


@tool("agent_tasks", "Latest tasks assigned to the agents and their result.")
def agent_tasks(ctx, params) -> Result:
    if not ctx.fleet:
        return no_available("fleet")
    tasks = ctx.fleet.latest(10)
    if not tasks:
        return Result("There are no tasks assigned.", {"tasks": []})
    return Result("\n".join(_text_task(t) for t in tasks), {"tasks": tasks})
