"""White's core: the same logic for the panel, Telegram and voice.

`White.message()` receives text and decides:
  1. Does a rule handle it? -> answer without AI (0 tokens).
  2. If not, it goes to the orchestrator (Claude), if there is a key and budget.

`White.run()` is the only door to a tool, whether the call comes from a
rule, from Claude or from the panel. The safety rules live here: read-only
mode, mandatory confirmation and the action log.

The class is split by topic: messages in `core_messages.py`, confirmations in
`core_confirm.py`, reminders and alerts in `core_context.py`.
"""

from __future__ import annotations

from .answer import Answer, ContextTool
from .config import Config
from .conversation import Conversation
from .core_confirm import Confirmations
from .core_context import ContextAlerts
from .core_messages import Messages
from .spending import ControlSpending
from .gaps import missing
from .tools import Tool, Result, load_all_of
from .pending_items import PendingItems
from .projects import Projects
from .log import LogActions
from .voice_silence import _mute

__all__ = ["White", "Answer", "ContextTool", "_mute"]


class White(Messages, Confirmations, ContextAlerts):
    def __init__(self, cfg: Config, spending: ControlSpending, log: LogActions,
                 pending_items: PendingItems, conversation: Conversation, orchestrator=None,
                 agents=None, vault=None, parts=None, fleet=None, notifier=None, reminders=None,
                 strongbox=None):
        self.cfg = cfg
        self.spending = spending
        self.log = log
        self.pending_items = pending_items
        self.conversation = conversation
        self.tools: dict[str, Tool] = load_all_of()
        self.orchestrator = orchestrator
        self.agents = agents
        self.vault = vault
        self.parts = parts
        self.fleet = fleet
        self.notifier = notifier
        self.reminders = reminders
        self.strongbox = strongbox
        # How to revert the latest reversible actions (same database as the log).
        from .undo import Undo
        self.undo = Undo(log.db, cfg.zone_hourly)
        # Multi-step commands that get cut halfway (long_tasks.py).
        from .long_tasks import TasksLong
        self.long_tasks = TasksLong(log.db, cfg.zone_hourly)
        # Job queue with steps, resumable and cancellable (job_queue.py).
        from .job_queue import QueueJobs
        self.jobs = QueueJobs(log.db, cfg.zone_hourly)
        # Settings from the panel (panel_settings.py): they override .env and apply live.
        from .panel_settings import SettingsPanel, base_of
        self.settings = SettingsPanel(log.db)
        self._base = base_of(cfg)
        self.permissions: dict[str, dict] = {}
        # Workshop projects: inside White's own folder in the vault.
        self.projects = Projects(vault.own, vault.clock) if vault else None
        self.only_query = cfg.mode == "query"
        self.refresh_settings()

    def refresh_settings(self) -> None:
        """Applies what was saved in the panel if it changed (a cheap one-row read)."""
        import json
        from .panel_settings import apply
        raw = self.settings.changed()
        if raw is None:
            return
        try:
            data = json.loads(raw) if raw else {}
        except ValueError:
            data = {}
        apply(self.cfg, self._base, data, self.notifier)
        self.permissions = data.get("permissions") or {}

    # ---------- tools ----------

    def role(self, who: str) -> str:
        """admin or family (profiles.py). Anyone who is not family is the administrator or the system."""
        from .profiles import ADMIN, FAMILY
        return FAMILY if who in self.cfg.family.values() else ADMIN

    def available(self, role: str = "admin") -> list[Tool]:
        """Tools that can be used in this mode and with this profile."""
        return [h for h in self.tools.values()
                if not (self.only_query and h.control) and self._allowed(h, role)]

    def _allowed(self, h: Tool, role: str) -> bool:
        """Profile (profiles.py) plus the panel permissions, which can only be stricter."""
        from .profiles import ADMIN, can
        p = self.permissions.get(h.name, {})
        if p.get("enabled") is False:
            return False
        if p.get("only_admin") and role != ADMIN:
            return False
        return can(role, h)

    def run(self, name: str, params: dict | None, who: str, channel: str) -> tuple[Result, int | None]:
        """Uses a tool. Returns (result, pending id or None)."""
        params = params or {}
        h = self.tools.get(name)
        if not h:
            return Result(f"I don't know the tool \"{name}\".", ok=False), None
        if self.only_query and h.control:
            return missing("I can only look things up from here", "permission", "you are on the read-only panel (port 8701); for actions open the full panel over the LAN or Tailscale (port 8700)"), None
        self.refresh_settings()
        if self.permissions.get(name, {}).get("enabled") is False:
            return Result(f'"{name}" is turned off in the panel settings.', ok=False), None
        from .profiles import NO_ALLOWED
        if not self._allowed(h, self.role(who)):
            self.log.note("denied", who, channel, {"tool": name}, NO_ALLOWED, ok=False)
            return Result(NO_ALLOWED, ok=False), None
        error = h.validate(params)
        if error:
            return Result(error, ok=False), None

        confirm = h.confirm or bool(self.permissions.get(name, {}).get("confirm"))
        if confirm and h.previous:
            error = h.previous(self, params)
            if error:
                return Result(error, ok=False), None
        if confirm:
            summary = h.text_confirmation(params)
            # Opening a page or an app is nothing that needs undoing: no warning.
            if h.irreversible and str(params.get("action", "")) not in (
                    "open_workshop", "open_url", "open_chrome", "open_app"):
                summary += " (careful: this cannot be undone)"
            id_ = self.pending_items.create(name, params, summary, who, channel)
            return Result(
                f'I need your confirmation to: {summary}. Say "yes" or press Confirm.',
                {"pending": id_},
            ), id_
        return self._shift(h, params, who, channel), None

    def _ctx(self, who: str, channel: str) -> ContextTool:
        return ContextTool(self.cfg, self.spending, self.conversation, who, channel, self.agents, self.vault,
                                   self.parts, self.projects, self.fleet, self.notifier, self.reminders,
                                   self.undo, self.strongbox, getattr(self, "library3d", None),
            getattr(self, "screen", None), self, getattr(self, "facts", None), getattr(self, "jobs", None), getattr(self, "states", None),
                                   getattr(self, "camera", None))

    def _shift(self, h: Tool, params: dict, who: str, channel: str) -> Result:
        ctx = self._ctx(who, channel)
        try:
            res = h.function(ctx, params)
        except Exception as exc:  # a broken tool must not take White down
            res = Result(f'Error in "{h.name}": {exc}', ok=False)
        recipe = res.data.pop("undo", None) if isinstance(res.data, dict) else None
        id_undo = None
        if recipe and res.ok:
            id_undo = self.undo.save(h.name, recipe, who)
        if h.control:
            self.log.note(h.name, who, channel, params, res.text, res.ok,
                                 reversible=id_undo is not None, id_undo=id_undo)
        self._context_tool(h.name, params, res, who)
        return res
