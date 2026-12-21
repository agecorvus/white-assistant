"""What White answers and what a tool gets to see when it runs."""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import Config
from .conversation import Conversation
from .spending import ControlSpending


@dataclass
class Answer:
    text: str
    via: str                       # rule:<name> | claude | no_ai
    tokens: int = 0
    cost_usd: float = 0.0
    alert: str = ""                # spending alert
    pending_items: list[int] = field(default_factory=list)  # actions to confirm
    data: dict = field(default_factory=dict)


@dataclass
class ContextTool:
    """What a tool gets to see when it runs."""

    cfg: Config
    spending: ControlSpending
    conversation: Conversation
    who: str
    channel: str
    agents: object = None        # ReportsAgents or None
    vault: object = None         # memory.Vault or None
    parts: object = None         # circuits.StoreParts or None
    projects: object = None      # projects.Projects (workshop in the vault) or None
    fleet: object = None          # fleet.Fleet (agent registry and tasks) or None
    notifier: object = None       # alerts.Notifier (priority and silence) or None
    reminders: object = None  # reminders.Reminders or None
    undo: object = None       # undo.Undo or None
    strongbox: object = None           # strongbox.StrongBox or None (names only; the secret goes through its use method)
    library3d: object = None   # library3d.Library3D or None (workshop 3D models)
    screen: object = None       # screen.Screen or None (White looks at the screen)
    white: object = None         # the core itself (routines use it to call other tools)
    facts: object = None         # fact_memory.FactMemory or None (what White learns about the user)
    jobs: object = None       # job_queue.JobQueue or None
    states: object = None        # states.States or None (on, asleep, off)
    camera: object = None         # camera.Camera or None (the server's camera)
