"""Questions: time, weather, spending, alerts, bots, encyclopedia, daily report."""

from __future__ import annotations

import re

from .base import Answer, Context, rule, use


def _day_report(ctx: Context, _m) -> str:
    """Report of the day: computed on the spot, without AI."""
    from .. import daily_report
    return daily_report.generate(ctx.white, ctx.white.cfg)["text"]


def _spending(ctx: Context, _m) -> str:
    text = ctx.spending.summary_text()
    return f"{ctx.treatment}, {text[0].lower()}{text[1:]}"


def name_model(model: str) -> str:
    for key, name in (("haiku", "Claude Haiku"), ("sonnet", "Claude Sonnet"), ("opus", "Claude Opus"),
                      ("flash-lite", "Gemini Flash-Lite"), ("flash", "Gemini Flash")):
        if key in model:
            return name
    return model


def _last_cost(ctx: Context, m) -> str:
    """"How much did that cost?", "why do you spend tokens?", "which model did you use?"."""
    portions = []
    if m[0].startswith("why"):
        portions.append("I only spend tokens when no rule knows the answer, and then I use the cheapest AI that "
                        "will do. This answer, the time, the spending or finding parts cost nothing.")
    latest = ctx.spending.latest(1)
    if latest:
        u = latest[0]
        question = u["reason"].split(": ", 1)[-1] if ": " in u["reason"] else ""
        about = f" (\"{question}\")" if question else ""
        portions.append(f"The last question sent to the AI{about} was answered by {name_model(u['model'])}: "
                        f"{u['tokens_in'] + u['tokens_out']} tokens, {u['cost_usd'] * 100:.3f} US cents.")
    else:
        portions.append("I haven't used the AI yet.")
    portions.append(ctx.spending.summary_text())
    return f"{ctx.treatment}, " + " ".join(portions)


_NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "eight": 8,
            "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30}


def minutes_of(text: str, now=None) -> int:
    """"for 2 hours", "half an hour", "until tomorrow" -> minutes. One hour if it does not say."""
    if "until tomorrow" in text:
        if now is None:
            return 8 * 60
        return ((24 - now.hour + 8) * 60 - now.minute) % (24 * 60) or 24 * 60   # until 8:00
    if "half an hour" in text or "half hour" in text:
        return 30
    n = re.search(r"\b(\d+|" + "|".join(_NUMBERS) + r")\s*(h\b|hours?|min\b|minutes?)", text)
    if not n:
        return 60
    figure = int(n[1]) if n[1].isdigit() else _NUMBERS[n[1]]
    return max(1, figure * (60 if n[2].startswith("h") else 1))


def _mute(ctx: Context, m) -> Answer:
    now = ctx.white.notifier.clock() if ctx.white.notifier else None
    return use(ctx, "silence_alerts", "mute", {"minutes": minutes_of(m.string, now)})


SEARCH = [
    rule("encyclopedia", r"^(search|look up|look in|check) (the )?(wikipedia|encyclopedia) (for|about|on) (?P<q>.+)$"
                         r"|^what does (the )?(wikipedia|encyclopedia) say about (?P<q2>.+)$",
         lambda ctx, m: use(ctx, "encyclopedia", "encyclopedia", {"query": m["q"] or m["q2"]})),
    rule("forum_technical", r"^(search|look in|check) (the )?(?P<f>electronics|arduino|robotics) forum (for|about|on) (?P<q>.+)$",
         lambda ctx, m: use(ctx, "encyclopedia", "forum_technical", {"query": m["q"], "forum": m["f"]})),
]

REPORT = [
    rule("report_day", r"^((give|show|tell) me )?(the |my )?(daily report|report( of the day)?)$"
                       r"|^how (is|was|did) my day( going| go)?$", _day_report),
]

SPENDING = [
    rule("cost_last", r"\bwhy (do|did|are|dont) you (spend|spending|use|using)( so (many|few))?( any)? tokens"
                      r"|\bhow much (did|has) (that|this|it|the last (question|answer|one)) cost"
                      r"|\bhow many tokens (did|have|has) (you|that|it)"
                      r"|\b(which|what) (model|ai) (did you use|have you used|answered|was that)\b", _last_cost),
    rule("spending", r"\bhow much (have i|did i|am i|do i) (spent|spend|spending)\b"
                     r"|\b(api|ai) (spending|cost)\b|^(the )?spending( this month| today)?$", _spending),
]

ALERTS = [
    rule("alerts", r"^((what|which|show me the|are there|do i have|any) )?(any |new |active )?alerts?"
                   r"( are there| do i have| pending| active)?$|^(is there|are there) (an |any )?(alerts?|problems?)$",
         "alerts_summary"),
    rule("mute", r"^(mute|silence|pause|stop)( the| my)? alerts\b|^(do not|dont) disturb( me)?\b", _mute),
    rule("remove_silence", r"^(unmute|reactivate|resume|enable)( the| my)? alerts$|^(remove|end|stop) the silence$",
         lambda ctx, _m: use(ctx, "silence_alerts", "remove_silence", {"minutes": 0})),
    rule("bots", r"^(how (is|are)|what is|status of|report (of|on)) (the |my )?(trading )?bots?( doing| going)?$", "bot_report"),
]

CLOCK = [
    rule("hour", r"\b(what time is it|tell me the time|what is the time|what (?P<day>day|date) is (it|today)|"
                 r"what is (the|todays) (?P<date>date))\b",
         lambda ctx, m: use(ctx, "date_time", "hour", {"what": "day" if m["day"] or m["date"] else "hour"})),
    rule("weather", r"(\b(what is the (weather|temperature)( like)?|how is the weather|will it rain|is it (raining|cold|hot))"
                    r"|^(the )?weather)( today| now| outside| tomorrow)?( in (?P<c>[a-z ]{2,30}))?$",
         lambda ctx, m: use(ctx, "weather", "weather", {"city": (m["c"] or "").strip()})),
]

DAY = [
    rule("summary_day", r"^((give|show) me )?(the |a |my )?(day |daily |todays |home )?(summary|briefing)( of the day| for today)?$"
                        r"|^(catch me up|brief me|bring me up to date|what is (on|happening) today|what do we have today|"
                        r"what did i miss|how is (everything|the house|home))$", "day_summary"),
]
