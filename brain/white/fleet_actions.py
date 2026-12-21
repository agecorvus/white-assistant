"""The allow list of the agents: which actions exist and which parameters they accept."""
from __future__ import annotations

import re
from dataclasses import dataclass


_NAME = re.compile(r"^[A-Za-z0-9@._:-]{1,80}$")   # service or container
_HOST = re.compile(r"^[A-Za-z0-9.-]{1,80}$")
_PACKAGE = re.compile(r"^[a-z0-9][a-z0-9+._-]{0,80}$")
_MAC = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")
SYSTEMS = ("windows", "fedora")   # change_system: GRUB entries of the PC


@dataclass(frozen=True)
class Action:
    description: str
    params: tuple[str, ...] = ()
    destructive: bool = False     # changes something: dry run and confirmation first
    terminal: bool = False        # free command: authorised per machine


# The same list exists in the agent (agents/status).
ACTIONS: dict[str, Action] = {
    "service_status": Action("Status of a systemd service", ("service",)),
    "service_log": Action("Last lines of a service's log", ("service",)),
    "disk_space": Action("Free space on the machine's disks"),
    "containers": Action("Docker containers and their status"),
    "ping": Action("Ping from the machine to another one on the network", ("host",)),
    "check_updates": Action("TrueNAS apps with a new version and what changes"),
    "search_package": Action("Whether a system package is installed or available", ("package",)),
    "catalog_apps": Action("Search apps in the TrueNAS catalog", ("app",)),
    "restart_service": Action("Restart a systemd service", ("service",), destructive=True),
    "restart_container": Action("Restart a Docker container", ("container",), destructive=True),
    # Maintenance: only if the app is not in use; TrueNAS takes a snapshot and allows rolling back.
    "update_app": Action("Update a TrueNAS app (if it is not in use)", ("app",), destructive=True),
    # Administration (agent installed with --admin): PackageKit + polkit, never on the TrueNAS.
    "install_package": Action("Install a system package", ("package",), destructive=True),
    "uninstall_package": Action("Remove a system package", ("package",), destructive=True),
    # Apps of the TrueNAS catalog: snapshot of ix-apps first and default values.
    "install_app": Action("Install an app from the TrueNAS catalog", ("app",), destructive=True),
    "terminal": Action("Free command in the machine's terminal", ("command",), destructive=True, terminal=True),
    # Power (Linux PC): the agent does it with polkit, never to "all".
    "turn_off_machine": Action("Turn the machine off", destructive=True),
    "restart_machine": Action("Restart the machine", destructive=True),
    "suspend_machine": Action("Suspend the machine", destructive=True),
    "lock_machine": Action("Lock the machine's session (Windows)", destructive=True),
    "open_app": Action("Open an app from the machine's list (Windows)", ("app",), destructive=True),
    # Open pages on the PC: only http/https, without credentials and from the machine's domains
    # (DOMAINS=).
    "open_url": Action("Open a web page in the machine's browser", ("url",), destructive=True),
    "open_workshop": Action("Open White's 3D workshop in the machine's browser (optional monitor: 1, 2...)", ("monitor",)),
    "open_chrome": Action("Open a page in Chrome on the machine", ("url",), destructive=True),
    "change_system": Action("Restart into another system (windows or fedora) with grub2-reboot",
                              ("system",), destructive=True),
    "turn_on_machine": Action("Turn a machine on with Wake-on-LAN (magic packet)", ("mac",), destructive=True),
}
POWER = ("turn_off_machine", "restart_machine", "suspend_machine", "lock_machine", "change_system",
           "turn_on_machine")

# Machines where installing, updating and opening things needs no previous dry run. Power, TrueNAS
# and router always keep the dry run and the "yes". To demand it everywhere: leave this set empty.
FREE_PC = frozenset({"open_app", "open_url", "open_chrome", "install_package", "update_app"})
MACHINE_FREE = "PC"


class ErrorTask(ValueError):
    """Task that cannot be assigned (action, parameters, machine or permission)."""


def reason_url(url: str) -> str:
    """Why a URL is not good to be opened on a machine (empty if it is)."""
    from urllib.parse import urlsplit
    if len(url) > 500 or any(c in url for c in "\r\n\x00 \t"):
        return "The URL must be a single line of up to 500 characters, without spaces"
    try:
        portions = urlsplit(url)
        host = portions.hostname
    except ValueError:
        return "Invalid URL"
    if portions.scheme not in ("http", "https") or not host:
        return "Only http or https addresses are opened"
    if portions.username is not None or portions.password is not None or "@" in portions.netloc:
        return "The URL cannot carry a user or a password"
    return ""


def validate_params(action: str, params: dict) -> dict:
    """Checks action and parameters. Returns the clean parameters."""
    a = ACTIONS.get(action)
    if not a:
        raise ErrorTask(f"Action not allowed: \"{action}\". Allowed: {', '.join(ACTIONS)}")
    params = params if isinstance(params, dict) else {}
    surplus = set(params) - set(a.params)
    if surplus:
        raise ErrorTask(f"Parameters \"{action}\" does not accept: {', '.join(sorted(surplus))}")
    clean = {}
    for p in a.params:
        value = str(params.get(p, "")).strip()
        if p == "monitor":  # optional: without it, the main monitor
            if value:
                if not value.isdigit() or not 1 <= int(value) <= 6:
                    raise ErrorTask(f'Invalid monitor: "{value}"')
                clean[p] = value
            continue
        if not value:
            raise ErrorTask(f'"{p}" is missing for "{action}"')
        if p in ("service", "container", "app") and not _NAME.match(value):
            raise ErrorTask(f'Invalid {p} name: "{value}"')
        if p == "package":
            value = value.lower()
            if not _PACKAGE.match(value):
                raise ErrorTask(f'Invalid package name: "{value}"')
        if p == "host" and not _HOST.match(value):
            raise ErrorTask(f'Invalid host: "{value}"')
        if p == "system":
            value = value.lower()
            if value not in SYSTEMS:
                raise ErrorTask(f"Invalid system: \"{value}\". It can be: {', '.join(SYSTEMS)}")
        if p == "url":
            reason = reason_url(value)
            if reason:
                raise ErrorTask(reason)
        if p == "command" and (len(value) > 500 or "\n" in value or "\x00" in value):
            raise ErrorTask("The command must be a single line of up to 500 characters")
        if p == "mac":
            value = value.lower().replace("-", ":")
            if not _MAC.match(value):
                raise ErrorTask(f'Invalid MAC: "{value}"')
        clean[p] = value
    return clean


def describe(action: str, params: dict) -> str:
    """Short sentence: "restart_service smbd"."""
    return " ".join([action, *[str(v) for v in params.values()]])
