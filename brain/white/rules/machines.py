"""Orders for the agents on each machine: services, containers, apps, packages, power, terminal.

Names of services and containers are case sensitive ("pihole-FTL"), so they are read
from the original text and not from the normalized one. Everything that changes
something exists twice: a dry run, and the real one that asks for confirmation.
"""

from __future__ import annotations

import re

from .base import Answer, Context, rule, use, without_prefix

_MACHINE = r"(?:on|in|of|from|to|at)\s+(?:the\s+|my\s+)?(?P<machine>[\w.-]+)[\s?!.]*$"
_NAME = r"(?P<x>[A-Za-z0-9@._:-]+)"
_DRY = r"^(dry run( of)?|simulate|test|try|in test mode)( to)? "


def _search(ctx: Context, pattern: str):
    return re.search(pattern, without_prefix(ctx.original), re.IGNORECASE)


def _task(action: str, name: str, *patterns: str, field: str | None = None):
    """Read-only question to an agent."""
    def ask(ctx: Context, _m):
        m = next(filter(None, (_search(ctx, p) for p in patterns)), None)
        if not m:
            return None
        params = {field: m["x"]} if field else {}
        return use(ctx, "ask_agent", name, {"machine": m["machine"], "action": action, "params": params})
    return ask


def _service(action: str, name: str):
    return _task(action, name, r"\bservice\s+" + _NAME + r"\s+" + _MACHINE,
                 _NAME + r"\s+service\s+" + _MACHINE, field="service")


def _restart(tool: str, name: str):
    def order(ctx: Context, _m):
        m = (_search(ctx, r"\b(?P<kind>service|container)\s+" + _NAME + r"\s+" + _MACHINE)
             or _search(ctx, _NAME + r"\s+(?P<kind>service|container)\s+" + _MACHINE))
        if not m:
            return None
        kind = m["kind"].lower()
        return use(ctx, tool, name, {"machine": m["machine"], "action": f"restart_{kind}", "params": {kind: m["x"]}})
    return order


_PC = r"(?:the |my )?(?P<machine>pc|computer|machine [\w.-]+)"
_POWER = re.compile(
    r"\b(?P<verb>(?:turn|switch|power)(?:ing)? off|shut(?:ting)? down|restart|reboot|suspend|sleep|put|switch|change|start|boot)(?:ing)? " + _PC
    + r"(?: (?P<sleep>to sleep))?(?: (?:in|into|to) (?P<system>windows|fedora|linux))?$"
    r"|\bturn(?:ing)? " + _PC.replace("machine>", "machine2>") + r" off$")


def _power(tool: str, name: str):
    """"shut down the PC", "restart the PC in Windows", "dry run suspend the PC"."""
    def order(ctx: Context, m):
        p = _POWER.search(m.string)
        if not p:
            return None
        machine = (p["machine"] or p["machine2"]).removeprefix("machine ")
        machine = "PC" if machine in ("pc", "computer") else machine
        verb, params = re.sub(r"(t?ing)\b", "", p["verb"] or "turn off"), {}
        if p["system"]:
            action = "change_system"
            params = {"system": "fedora" if p["system"] == "linux" else p["system"]}
        elif verb in ("turn off", "switch off", "shut down", "power off"):
            action = "turn_off_machine"
        elif verb in ("suspend", "sleep") or p["sleep"]:
            action = "suspend_machine"
        elif verb in ("restart", "reboot"):
            action = "restart_machine"
        else:
            return None   # "start the PC" with no system is turning it on: another rule
        return use(ctx, tool, name, {"machine": machine, "action": action, "params": params})
    return order


def _update_app(tool: str, name: str):
    def order(ctx: Context, _m):
        m = _search(ctx, r"\bapp\s+" + _NAME + r"\s+" + _MACHINE) or _search(ctx, _NAME + r"\s+app\s+" + _MACHINE)
        if not m:
            return None
        return use(ctx, tool, name, {"machine": m["machine"], "action": "update_app", "params": {"app": m["x"]}})
    return order


def _package(tool: str, name: str):
    """"install htop on the server", "uninstall htop from the server", "install the app jellyfin on the nas".

    A system package on Linux machines; with "app", an app of the TrueNAS catalog."""
    def order(ctx: Context, _m):
        m = _search(ctx, r"\b(?P<v>install|uninstall|remov)(?:e|ing)?\s+(?:the\s+)?(?:(?P<app>app)\s+|(?:package|program)\s+)?"
                    + _NAME + r"(?:\s+(?P<app2>app))?\s+" + _MACHINE)
        if not m:
            return None
        remove = m["v"].lower() != "install"
        if m["app"] or m["app2"]:
            if remove:
                return Answer("I don't remove apps from the TrueNAS: it deletes data and is hard to undo. "
                              "Do it from its web page.", name)
            action, params = "install_app", {"app": m["x"].lower()}
        else:
            action, params = ("uninstall_package" if remove else "install_package"), {"package": m["x"].lower()}
        return use(ctx, tool, name, {"machine": m["machine"], "action": action, "params": params})
    return order


# Packages White must never install by voice. Add names here to veto them.
NEVER_INSTALL: set[str] = set()


def _install_on_pc(ctx: Context, _m) -> Answer | None:
    """"install htop": with no machine, the package goes to the user's PC (after a "yes")."""
    m = re.match(r"^install\s+(?:the\s+)?(?:(?:package|program|tool)\s+)?(?P<x>[a-z0-9][a-z0-9+._-]{0,80})[\s?!.]*$",
                 without_prefix(ctx.original).lower())
    if not m or m["x"].rstrip(".") in NEVER_INSTALL:
        return None
    return use(ctx, "run_agent_task", "install_in_pc",
               {"machine": "PC", "action": "install_package", "params": {"package": m["x"].rstrip(".")}})


def _terminal(ctx: Context, _m) -> Answer | None:
    m = _search(ctx, r"terminal\s+(?:of|on|in)\s+(?:the\s+)?(?P<machine>[\w.-]+)(?:\s+of\s+them)?\s*(?:(?:run|execute)\b)?\s*:?\s*(?P<o>.+)$")
    if not m:
        return None
    machine = "all_of" if m["machine"] == "all" else m["machine"]
    return use(ctx, "agent_terminal", "terminal", {"machine": machine, "command": m["o"].strip()})


def _name_device(ctx: Context, _m) -> Answer | None:
    """"device 192.168.1.50 is Ana's phone": read from the original, which keeps dots and colons."""
    m = re.search(r"device\s+(?P<d>[0-9A-Za-z.:-]+)\s+(?:is|as)\s+(?:the |a |an |my )?(?P<n>.+?)[\s.!]*$",
                  ctx.original, re.IGNORECASE)
    if not m:
        return None
    return use(ctx, "name_device", "name_device", {"device": m["d"], "name": m["n"]})


NETWORK = [
    rule("network_map", r"^(show me |give me )?(the |my )?(network map|map of (the|my) network)$"
                        r"|^(what|which) (machines|agents) are there( on (the|my) network)?$", "network_map"),
    rule("name_device", r"^(i know )?(the )?device \S.* (is|as) ", _name_device),
    rule("network_devices", r"^(what |which |list (the )?|show me (the )?)?(network |unknown |new |connected )?devices"
                            r"( are there| are| do i have| connected| on (the|my) network)*$"
                            r"|^(what|who) is connected( to (the|my) (network|wifi))?$", "network_devices"),
    rule("agent_tasks", r"^((what|how) are |show me |latest )?(the )?(agent tasks|tasks of the agents)( doing| going)?$",
         "agent_tasks"),
]

CHANGES = [
    rule("try_out_restart", _DRY + r"(restart|restarting) (the )?(service|container|\S+ (service|container))\b",
         _restart("dry_run_agent_task", "try_out_restart")),
    rule("restart", r"^(restart|reboot) (the )?(service|container|\S+ (service|container)) ",
         _restart("run_agent_task", "restart")),
    rule("try_out_power", _DRY + _POWER.pattern.split("|\\bturn(?:ing)? ")[0].replace(r"\b(?P<verb>", "(?P<verb>", 1),
         _power("dry_run_agent_task", "try_out_power")),
    rule("power", "^(?=(turn|switch|shut|power|restart|reboot|suspend|sleep|put|change|start|boot) )(" + _POWER.pattern + ")",
         _power("run_agent_task", "power")),
    rule("check_updates", r"^(are there |any |what |check( for)? |look for )?(app )?(updates|outdated apps|apps to update)"
                          r"( pending| are there)? (on|in|for|of) ",
         _task("check_updates", "check_updates", r"(?:updates|apps).*?\s(?:for\s+(?P<machine>[\w.-]+)[\s?!.]*$)",
               r"(?:updates|apps).*?\s" + _MACHINE)),
    rule("try_out_update_app", _DRY + r"(update|updating) (the )?(app|\S+ app) ",
         _update_app("dry_run_agent_task", "try_out_update_app")),
    rule("update_app", r"^update (the )?(app|\S+ app) ", _update_app("run_agent_task", "update_app")),
    rule("search_package", r"^(is (the package )?\S+ installed|(search|look) for the package) ",
         _task("search_package", "search_package", r"is\s+(?:the\s+package\s+)?" + _NAME + r"\s+installed\s+" + _MACHINE,
               r"package\s+" + _NAME + r"\s+" + _MACHINE, field="package")),
    rule("try_out_package", _DRY + r"(install|uninstall|remov)(e|ing)?\b", _package("dry_run_agent_task", "try_out_package")),
    rule("package", r"^((install|uninstall) |remove (the )?(package|program|app|\S+ app) )", _package("run_agent_task", "package")),
    rule("install_in_pc", r"^install ", _install_on_pc),
    rule("service_status", r"^(how is|(the )?status of|is) (the )?(service|\S+ service) ",
         _service("service_status", "service_status")),
    rule("service_log", r"^(show me |give me )?(the )?logs? (of|for) (the )?(service|\S+ service) ",
         _service("service_log", "service_log")),
    rule("disk_space", r"^(how much )?(free )?(disk )?space( free| left| is there| is left)* (on|in|of) ",
         _task("disk_space", "disk_space", r"space.*?\s" + _MACHINE)),
    rule("containers", r"^(what |which |list (the )?|show me (the )?)?containers (are there |running |are )?(on|in|of) ",
         _task("containers", "containers", r"containers.*?\s" + _MACHINE)),
    rule("ping", r"^ping (to )?\S.* from ",
         _task("ping", "ping", r"ping\s+(?:to\s+)?(?P<x>[A-Za-z0-9.-]+)\s+from\s+(?:the\s+)?(?P<machine>[\w.-]+)[\s?!.]*$",
               field="host")),
    rule("terminal", r"^(in |on )?(the )?terminal (of|on|in) ", _terminal),
]

STATUS = [
    rule("machines", r"\b(how (are|is)|status of)\b.*\b(machines|mini ?pcs?|truenas|nas|servers?|pc)\b", "machines_status"),
    rule("turn_on_pc", r"^((turn|switch|power) on|wake( up)?|start|boot) (the |my )?(pc|computer)( up)?$"
                       r"|^turn (the |my )?(pc|computer) on$", "turn_on_pc"),
    rule("delete_history", r"\b(delete|clear|empty|erase)( the| my)?( chat)? history\b", "delete_history"),
]
