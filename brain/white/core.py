"""White's core: the same logic for the panel, Telegram and voice.

`White.message()` receives text and decides:
  1. Does a rule handle it? -> answer without AI (0 tokens).
  2. If not, it goes to the orchestrator (Claude), if there is a key and budget.

`White.execute()` is the only door to a tool, whether the call comes from a
rule, from Claude or from the panel. The safety rules live here: read-only
mode, mandatory confirmation and the action log.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import rules
from .config import Config
from .conversation import Conversation
from .spending import ControlSpending
from .gaps import missing
from .tools import Tool, Result, load_all_of
from .pending_items import PendingItems
from .projects import Projects
from .log import LogActions, pin_down_command, drop_command


import re as _re
_URL = _re.compile(r"https?://\S+|\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?:/\S*)?|\bwww\.\S+", _re.I)


def _without_urls(text: str) -> str:
    t = _URL.sub("", text or "")
    return _re.sub(r"\s{2,}", " ", _re.sub(r"\s+([,.;:])", r"\1", t)).strip(" ,;:")


# Voice commands that, when they go well, are obeyed in silence.
_SILENCE_VOICE = {"camera_turn_on", "open_workshop_pc", "panel", "part",
                 "workshop_view", "workshop_size", "workshop_size_n", "workshop_delete", "workshop_rotate",
                 "workshop_rotate_axis", "workshop_move", "workshop_several", "assemble_project", "camera_turn_off", "camera_size",
                 "open_project", "exploded_open", "exploded_mount", "home_open", "mute",
                 "remove_silence", "screen_stop"}
_FAILURE = _re.compile(r"\b(no|not|error|fail\w*|missing|without|impossible|nothing|cannot|can't)\b", _re.I)
_STAMP_SILENCE = "[silence]"


def _mute(resp, channel: str) -> None:
    """By voice, a command that worked gets no reply. Failures and confirmations do."""
    if channel != "voice":
        resp.text = (resp.text or "").replace(_STAMP_SILENCE, "").strip() or "Done."
        return
    t = (resp.text or "").strip()
    name = resp.via.split(":", 1)[-1]
    if t.startswith(_STAMP_SILENCE) and not resp.pending_items:
        resp.text = ""
    elif name in _SILENCE_VOICE and not resp.pending_items and (t == "Done." or not _FAILURE.search(t)):
        resp.text = ""
    else:
        resp.text = _without_urls(t.replace(_STAMP_SILENCE, ""))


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


# Tools that do not count as "context" for reminders: either the system itself launches them, or
# they would create the reminder and fire it at once.
_WITHOUT_CONTEXT = {"machines_status", "alerts_summary", "date_time", "create_reminder",
                 "list_reminders", "remove_reminder", "undo_last"}


class White:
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

    # ---------- reminders with context ----------

    def _context_tool(self, name: str, params: dict, res: Result, who: str) -> None:
        """What a tool has just done may trigger reminders."""
        if not self.reminders:
            return
        if name == "machines_status":
            status = {e["name"]: e["online"] for e in res.data.get("machines", []) if "name" in e}
            skip = self.reminders.observe_machines(status)
        elif not res.ok or name in _WITHOUT_CONTEXT or who == "panel":
            return
        else:
            skip = self.reminders.event(self._text_event(name, params, res), name)
        if skip:
            from .reminders import text_fired
            res.text += text_fired(skip)
            res.data = {**res.data, "reminders": skip}

    def _text_event(self, name: str, params: dict, res: Result) -> str:
        """"open_project" + parameters + the project name and its parts (arduino_uno...)."""
        portions = [name, *[str(v) for v in params.values() if isinstance(v, (str, int, float))]]
        for key in ("project", "guide", "title", "name"):
            if isinstance(res.data.get(key), str):
                portions.append(res.data[key])
        if name == "open_project" and self.projects and isinstance(res.data.get("project"), str):
            try:
                parts = self.projects.load(res.data["project"]).get("assembly", {}).get("parts", {})
                portions += [p.get("kind", "") for p in parts.values() if isinstance(p, dict)]
            except (KeyError, OSError, ValueError, AttributeError):
                pass
        return " ".join(portions)

    def context(self, event: str) -> list[dict]:
        """Event sent by the panel (e.g. "open workshop")."""
        return self.reminders.event(event, event) if self.reminders else []

    def all_of_the_alerts(self) -> list[dict]:
        """Alerts from the agents and the fleet, with priority and in order."""
        from .alerts import sort
        listing = self.agents.alerts() if self.agents else []
        if self.fleet:
            listing += self.fleet.alerts(self.cfg.machines)
        if self.reminders:
            listing += self.reminders.alerts()
        listing += self._alerts_ai()
        listing += self.long_tasks.alerts()
        listing += self.jobs.alerts()
        from . import watchdog
        from datetime import datetime
        from zoneinfo import ZoneInfo
        listing += watchdog.alerts(self.cfg.dir_data / "watchdog.json", datetime.now(ZoneInfo(self.cfg.zone_hourly)))
        return sort(listing)

    def _alerts_ai(self) -> list[dict]:
        """AI down (ai_status.py) or spending limit reached: White carries on, rules only."""
        from .ai_status import MACHINE_ALERT
        if not self.cfg.provider_active("claude"):
            return []
        listing = []
        status = getattr(self.orchestrator, "status", None)
        if status:
            listing += status.alerts()
        aut = self.spending.authorize("claude")
        if not aut.allowed:
            listing.append({"machine": MACHINE_ALERT, "level": "alert", "priority": "important",
                          "message": f"{aut.reason} I only take simple commands."})
        # Spending alerts at 80% (and Gemini/GPT blocks); a blocked Claude is already shown above.
        listing += [a for a in self.spending.alerts() if not (a["machine"] == "IA Claude" and not aut.allowed)]
        return listing

    # ---------- confirmations ----------

    def confirm(self, id_: int, who: str, channel: str) -> Result:
        if self.only_query:
            return Result("Actions cannot be confirmed from here.", ok=False)
        if self.role(who) != "admin":
            from .profiles import NO_ALLOWED
            return Result(NO_ALLOWED, ok=False)
        p = self.pending_items.take(id_)
        if not p:
            return Result("That action is no longer pending (done, cancelled or expired).", ok=False)
        h = self.tools[p["tool"]]
        if self._touches_trial(h):
            return self._premiere(h, p, who, channel)
        res = self._shift(h, p["parameters"], who, channel)
        self.pending_items.close(id_, "done" if res.ok else "failed", res.text)
        return res

    # ---------- trial run the first time ----------

    def _touches_trial(self, h: Tool) -> bool:
        if not (self.cfg.trial_first_time and h.simulate):
            return False
        with self.log.db.cursor() as cur:
            f = cur.execute("SELECT 1 FROM tools_premiered WHERE name = ?", (h.name,)).fetchone()
        return f is None

    def _premiere(self, h: Tool, p: dict, who: str, channel: str) -> Result:
        """First time: it is simulated, nothing is touched, and the real action waits for another "yes"."""
        ctx = self._ctx(who, channel)
        try:
            sim = h.simulate(ctx, p["parameters"])
        except Exception as exc:  # a broken simulation must not take White down either
            sim = Result(f'Error while simulating "{h.name}": {exc}', ok=False)
        self.log.note(h.name + " (trial)", who, channel, p["parameters"], sim.text, sim.ok)
        self.pending_items.close(p["id"], "trial", sim.text)
        alert = f'This is the first time I use "{h.name}", so I did a trial run without touching anything.'
        if not sim.ok:
            return Result(f"{alert} {sim.text} I won't do it for real until the trial goes well.",
                             sim.data, ok=False)
        with self.log.db.cursor() as cur:
            cur.execute("INSERT OR IGNORE INTO tools_premiered (name, ts) VALUES (?, ?)",
                        (h.name, self.pending_items._clock().isoformat(timespec="seconds")))
        fresh = self.pending_items.create(h.name, p["parameters"], p["summary"], who, channel)
        return Result(f"{alert} {sim.text} If that looks right, say \"yes\" again and I'll do it for real.",
                         {**sim.data, "trial": True, "pending": fresh})

    def cancel(self, id_: int, who: str, channel: str) -> Result:
        if self.role(who) != "admin":
            from .profiles import NO_ALLOWED
            return Result(NO_ALLOWED, ok=False)
        if self.pending_items.cancel(id_):
            self.log.note("cancel", who, channel, {"pending": id_}, "cancelled")
            return Result("Cancelled. I haven't done anything.")
        return Result("That action is no longer pending.", ok=False)

    # ---------- messages ----------

    def message(self, text: str, channel: str, who: str = "user", ai: str | None = None) -> Answer:
        """`ai`: level picked in the chat (auto | quick | medium | powerful); see ai_choice.py."""
        # The action log keeps the original command, the AI used and its cost.
        marks = pin_down_command(text)
        try:
            return self._message(text, channel, who, ai)
        finally:
            drop_command(marks)

    def _message(self, text: str, channel: str, who: str, ai: str | None) -> Answer:
        self.refresh_settings()
        # "with opus: ..." picks the AI; the prefix is removed so the rules understand the rest (and
        # it is not repeated in the history sent to the AI).
        from .ai_choice import remove_prefix
        text, in_message = remove_prefix(text)
        # A password said in the chat is not stored and never reaches the AI or the log.
        from .strongbox import HOW_SAVE, seems_secret
        if seems_secret(text):
            self.conversation.note("user", "[message with a password: not stored]", channel)
            self.log.note("secret_in_chat", who, channel, {}, "not stored and not sent to the AI")
            resp = Answer(f"{self.cfg.treatment}, I'm not storing that or passing it on to anyone. {HOW_SAVE} "
                             "If it was a real password, you had better change it.", "rule:secret")
            self.conversation.note("white", resp.text, channel, resp.via)
            return resp
        self.conversation.note("user", text, channel)
        ctx = rules.Context(spending=self.spending, treatment=self.cfg.treatment,
                              tone=self.cfg.tone, white=self, who=who, channel=channel)
        # A message only triggers reminders that already existed (not the one it creates).
        earlier = self.reminders.pending_items_ids() if self.reminders else set()
        from .long_tasks import PATTERN_RESUME
        resume = bool(PATTERN_RESUME.match(rules.normalize(text)))
        r = None if resume else rules.resolve(text, ctx)
        if resume:  # goes before the rules because it may use the AI
            resp = self._resume(who, channel)
        elif r:
            resp = Answer(r.text, f"rule:{r.rule}", pending_items=r.pending_items, data=r.data)
        elif self.orchestrator and self.cfg.provider_active("claude"):
            try:
                choice = self.orchestrator.choose(text, self.role(who), ai, in_message)
                resp = self.orchestrator.reply(text, self, who, channel, choice=choice)
            except Exception as e:  # noqa: BLE001 - White never goes silent
                self.log.note("failure_internal", who, channel, {"kind": type(e).__name__},
                                     str(e)[:300], ok=False)
                resp = Answer(
                    f"{self.cfg.treatment}, something failed inside while processing that "
                    f"({type(e).__name__}) and I don't know whether all of it was done. I've noted it in the log; "
                    "check the list of actions before repeating it.",
                    "error",
                )
        else:
            resp = Answer(
                f"{self.cfg.treatment}, I can't understand that without AI. Something needs configuring: the Claude key "
                '(sudo bash scripts/setup/put_key.sh on the server) and restarting White. Meanwhile, say "help" '
                "to see the commands I understand without AI.",
                "without_ai",
            )
        if earlier:
            self._reminders_message(text, resp, earlier)
        _mute(resp, channel)  # voice: no URLs/IPs, and no reply to commands that went well
        if resp.text or channel != "voice":
            self.conversation.note("white", resp.text, channel, resp.via)
        return resp

    def _resume(self, who: str, channel: str) -> Answer:
        """"Resume": continues the last interrupted task without repeating what was done."""
        from .long_tasks import text_status
        if self.role(who) != "admin":
            from .profiles import NO_ALLOWED
            return Answer(NO_ALLOWED, "rule:resume")
        t = self.long_tasks.interrupted()
        if not t:
            return Answer("I have nothing unfinished from the last 24 hours.", "rule:resume")
        if not (self.orchestrator and self.cfg.provider_active("claude")):
            return Answer(text_status(t) + "\nI need the AI to continue, and it is not configured right now.",
                             "rule:resume")
        self.log.note("resume", who, channel, {"task": t["id"]}, t["text"][:200])
        try:
            return self.orchestrator.reply(t["text"], self, who, channel, resume=t)
        except Exception as e:  # noqa: BLE001 - never silent
            return Answer(f"{self.cfg.treatment}, I couldn't resume it ({type(e).__name__}). "
                             "It is still noted.", "error")

    def _reminders_message(self, text: str, resp: Answer, earlier: set[int]) -> None:
        """What you say is context too: "open the arduino project" triggers the Arduino one."""
        from .reminders import text_fired
        skip = self.reminders.event(text, "message", only=earlier)
        if skip:
            resp.text += text_fired(skip)
            resp.data = {**resp.data, "reminders": resp.data.get("reminders", []) + skip}
