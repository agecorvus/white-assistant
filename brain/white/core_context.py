"""Part of White: reminders triggered by context, and the list of alerts."""
from __future__ import annotations

from .tools import Result


# Tools that do not count as "context" for reminders: either the system itself launches them, or
# they would create the reminder and fire it at once.
_WITHOUT_CONTEXT = {"machines_status", "alerts_summary", "date_time", "create_reminder",
                 "list_reminders", "remove_reminder", "undo_last"}


class ContextAlerts:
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
