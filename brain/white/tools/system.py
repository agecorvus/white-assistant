"""General tools: time, spending and history."""

from datetime import datetime
from zoneinfo import ZoneInfo

from .base import Result, tool

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def _time_answer(now, treatment_word: str) -> str:
    """Only the time, without comments nobody asked for."""
    return f"It is {now:%H:%M}."


@tool("date_time", "Current date and time at the user's home. "
             '"what": "hour" (only the time), "day" (only the date) or "everything" (default).',
             parameters={"what": {"type": "string", "enum": ["hour", "day", "everything"]}})
def date_time(ctx, params) -> Result:
    now = datetime.now(ZoneInfo(ctx.cfg.zone_hourly))
    what = (params or {}).get("what", "everything")
    if what == "hour":   # "what time is it?" -> only the time
        return Result(_time_answer(now, ctx.cfg.treatment),
                         {"iso": now.isoformat(timespec="minutes")})
    if what == "day":
        return Result(f"Today is {DAYS[now.weekday()]}, {MONTHS[now.month - 1]} {now.day}, "
                         f"{ctx.cfg.treatment}.",
                         {"iso": now.isoformat(timespec="minutes")})
    text = (f"It is {now:%H:%M} on {DAYS[now.weekday()]}, "
             f"{MONTHS[now.month - 1]} {now.day}, {now.year}.")
    return Result(text, {"iso": now.isoformat(timespec="minutes")})


@tool("show_spending",
             "Spending on AI APIs (Claude, Gemini, GPT) today and this month, with its limits.")
def show_spending(ctx, params) -> Result:
    return Result(ctx.spending.summary_text(), ctx.spending.summary())


@tool("delete_history",
             "Deletes the conversation history shown in the panel. It does not delete notes or logs.",
             confirm=True, control=True, irreversible=True,
             summary=lambda p: "Delete the panel's conversation history")
def delete_history(ctx, params) -> Result:
    n = ctx.conversation.delete()
    return Result(f"History deleted ({n} messages).", {"borrados": n})
