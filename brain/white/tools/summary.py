"""Summary of the day: machines, alerts, reminders and spending at a glance (no AI)."""

from __future__ import annotations

from .alerts import alerts_summary
from .base import Result, tool
from .machines import machines_status
from .reminders import list_reminders
from .system import show_spending


@tool("day_summary",
             "Summary of the day in a single answer: machines that are on, alerts, pending reminders and AI spending.")
def day_summary(ctx, params) -> Result:
    portions, data = [], {}
    for title, function in (("Machines", machines_status), ("Alerts", alerts_summary),
                            ("Reminders", list_reminders), ("Spending", show_spending)):
        try:
            r = function(ctx, {})
        except Exception as e:  # one broken piece does not bring the summary down
            portions.append(f"{title}: I could not check it ({type(e).__name__}).")
            continue
        portions.append(f"{title}: {r.text}")
        data[title.lower()] = r.data
    return Result("\n".join(portions), data)
