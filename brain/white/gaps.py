"""Clear messages when something is missing.

"When it can't do something, it must say exactly why and what it needs (the
missing permission, piece of data or hardware) instead of a vague answer."

Every "I can't" from a tool goes through `missing()`: it says what cannot be
done, what kind of thing is missing and how to get it. The panel also receives
it as data.
"""

from __future__ import annotations

from .tools.base import Result

KINDS = {
    "permission": "A permission is missing",
    "datum": "A piece of data is missing",
    "hardware": "Hardware is missing",
    "configuration": "Something needs configuring",
    "service": "A piece of White is missing",
}

# Internal pieces that may be missing (mostly if White started halfway).
_RESTARTS = 'restart White and, if it goes on, look at "sudo docker compose logs --tail 50 brain"'
COMPONENTS = {
    "devices": ("I don't have the list of devices on the network", "configuration",
                     "some machine's agent has to send its ARP table (ARP=1 in its agent.env; see docs/agents.md)"),
    "fleet": ("I can't talk to the agents on the machines", "service", f"the agent registry; {_RESTARTS}"),
    "agents": ("I don't have the agents' reports", "service", f"the report receiver; {_RESTARTS}"),
    "catalog": ("I can't open the parts catalogue", "service", f"the parts table; {_RESTARTS}"),
    "reminders": ("I can't use the reminders", "service", f"the reminders table; {_RESTARTS}"),
    "alerts": ("I can't manage the alerts", "service", f"the notifier; {_RESTARTS}"),
    "library3d": ("I don't have the 3D model library", "configuration",
                     "mount /srv/white/models3d in the container (WHITE_MODELS3D) and deploy again"),
    "screen": ("I can't see your screen", "configuration",
                 "install the watcher on the PC (agents/screen/README.md) with its own token"),
    "camera": ("I can't use the camera", "service",
               'the "camera" container (docker compose --profile camera up -d camera)'),
    "undo": ("I can't undo", "service", f"the list of things to undo; {_RESTARTS}"),
    "strongbox": ("The strongbox is not open", "configuration",
             "create its key on the server with sudo bash scripts/setup/strongbox.sh init and restart White"),
    "vault": ("I can't save or open notes or projects", "configuration",
               "mount the Obsidian vault: WHITE_VAULT in .env and the volume in docker-compose.yml"),
}


def text(what: str, kind: str, how: str) -> str:
    return f"{what}. {KINDS.get(kind, 'Something is missing')}: {how}."


def missing(what: str, kind: str, how: str, **data) -> Result:
    return Result(text(what, kind, how), {**data, "missing": {"kind": kind, "what": what, "how": how}}, ok=False)


def no_available(component: str) -> Result:
    return missing(*COMPONENTS[component])
