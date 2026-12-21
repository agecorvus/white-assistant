"""Reminders: at a time, with a context or when a machine turns on.

- `create_reminder`: from the user's own sentence.
- `list_reminders`: the pending ones and the ones that just fired.
- `remove_reminder`: closes it (it is not deleted from the table).

They only touch White's database, so they ask for no confirmation; in query mode they
cannot be created or removed. The logic lives in `white/reminders.py`.
"""

from __future__ import annotations

from ..reminders import ErrorReminder, describe
from ..undo import recipe
from ..gaps import no_available
from .base import Result, tool


def _no_has() -> Result:
    return no_available("reminders")


@tool("create_reminder",
             "Creates a reminder from the user's own sentence: at a time (\"tomorrow at 9\", "
             '"in 20 minutes"), with a context ("when I open the Arduino project") or when a '
             'machine turns on ("when I turn on the PC").',
             parameters={"phrase": {"type": "string", "description": "The user's sentence, complete"}},
             required=["phrase"], control=True)
def create_reminder(ctx, params) -> Result:
    if not ctx.reminders:
        return _no_has()
    try:
        r = ctx.reminders.create(params["phrase"], ctx.channel)
    except ErrorReminder as exc:
        return Result(str(exc), ok=False)
    if r["kind"] == "context":
        extra = f" It fires when these appear together: {', '.join(r['words'])}."
    else:
        extra = ""
    return Result(f"Reminder noted: {describe(r)}.{extra}", {
        "reminder": r,
        "undo": recipe("remove_reminder", {"id": r["id"]}, f"create the reminder no. {r['id']}")})


@tool("list_reminders", "Pending reminders and the ones that fired recently.")
def list_reminders(ctx, params) -> Result:
    if not ctx.reminders:
        return _no_has()
    listing = ctx.reminders.active()
    if not listing:
        return Result('You have no reminders. Try: "remind me to buy resistors when I open '
                         'the Arduino project".', {"reminders_listing": []})
    pend = [describe(r) for r in listing if r["status"] == "pending"]
    skipped = [f"no. {r['id']}: \"{r['text']}\"" for r in listing if r["status"] == "notified"]
    portions = []
    if skipped:
        portions.append("Already fired: " + "; ".join(skipped) + ".")
    if pend:
        portions.append("Pending: " + "; ".join(pend) + ".")
    return Result(" ".join(portions) + ' To remove one: "remove reminder 3".',
                     {"reminders_listing": listing})


@tool("remove_reminder", "Removes a reminder (pending or already fired) by its number.",
             parameters={"id": {"type": "integer", "description": "Number of the reminder"}},
             required=["id"], control=True)
def remove_reminder(ctx, params) -> Result:
    if not ctx.reminders:
        return _no_has()
    try:
        r = ctx.reminders.remove(int(params["id"]))
    except (ErrorReminder, ValueError) as exc:
        return Result(str(exc), ok=False)
    return Result(f"Removed the reminder no. {r['id']} (\"{r['text']}\").", {
        "reminder": r,
        "undo": recipe("reactivate_reminder", {"id": r["id"], "status": r.get("status_before", "pending")},
                           f"remove the reminder no. {r['id']}")})
