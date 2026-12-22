"""Daily report: at most 10 lines with what matters.

Built only from what is already there: the action log, the traffic lights, the
AI spending and the pending confirmations. It calls no AI and creates no
scheduled tasks: it is a function called from the panel, from a command or from
the weekly thread.
"""
from __future__ import annotations

from datetime import datetime

MAX_LINES = 10


def _hour_valid(text: str) -> str:
    try:
        h, m = text.split(":")
        if 0 <= int(h) < 24 and 0 <= int(m) < 60:
            return f"{int(h):02d}:{int(m):02d}"
    except ValueError:
        pass
    return "08:00"


def build(now: datetime, log, cards: list[dict], spending, pending_items: list[dict],
              weekly: bool = False) -> dict:
    """Returns {date, lines, text}. `lines` never exceeds MAX_LINES."""
    day = now.strftime("%Y-%m-%d")
    rows = [f for f in log.latest(500) if str(f["ts"]).startswith(day)]
    failures = [f for f in rows if not f["ok"]]
    completed = [f for f in rows if f["ok"]]
    lines: list[str] = []

    if failures:
        lines.append(f"Failures today: {len(failures)}")
        for f in failures[:2]:
            lines.append(f"  · {f['action']}: {str(f['result'])[:70]}")
    else:
        lines.append("Failures today: none")

    if completed:
        account: dict[str, int] = {}
        for f in completed:
            account[f["action"]] = account.get(f["action"], 0) + 1
        top = ", ".join(f"{a} ×{n}" if n > 1 else a for a, n in sorted(account.items(), key=lambda x: -x[1])[:3])
        word = "action" if len(completed) == 1 else "actions"
        lines.append(f"White has done {len(completed)} {word}: {top}")
    else:
        lines.append("White has not done anything today")

    for t in cards[:3]:
        lines.append(f"{t['icon']} {t['name']}: {t['text']}" + (f" ({t['reasons'][0]})" if t["reasons"] else ""))
    if len(cards) > 3:
        worst = sum(1 for t in cards[3:] if t["status"] != "green")
        lines.append(f"{len(cards) - 3} more machines: {worst} with a warning")

    res = spending.summary()
    total = sum(v["today_usd"] for v in res.values())
    lines.append(f"AI spending today: {total:.4f} USD")

    lines.append(f"Pending confirmations: {len(pending_items)}" if pending_items else "No pending confirmations")

    if weekly:
        bad_ones = [t["name"] for t in cards if t["status"] == "red"]
        lines.append("Weekly health: " + ("red on " + ", ".join(bad_ones) if bad_ones else "no reds at all"))

    lines = lines[:MAX_LINES]
    return {"date": day, "weekly": weekly, "lines": lines, "text": "\n".join(lines)}


def generate(j, cfg, weekly: bool | None = None) -> dict:
    """Builds the report from the real state of the brain `j` (the White object)."""
    from . import lights
    from .tools import machines as machines_mod
    now = j.vault.clock() if j.vault else datetime.now()
    if weekly is None:
        weekly = now.weekday() == 6
    reports = j.agents.all_of() if j.agents else {}
    cards = lights.cards(cfg.machines, machines_mod.measure(cfg.machines), reports, j.log)
    inf = build(now, j.log, cards, j.spending, j.pending_items.open_ones(), weekly)
    inf["hour_configured"] = _hour_valid(cfg.report_hour)
    return inf


def save(j, report: dict) -> str | None:
    """Writes the report to 80-White/reports/ (only there; one note per day)."""
    if not j.vault:
        return None
    path = f"reports/report-{report['date']}.md"
    body = f"# Report for {report['date']}\n\n" + "\n".join(
        l if l.startswith("  ") else f"- {l}" for l in report["lines"]) + "\n"
    j.vault.rewrite(path, body)
    return f"{j.vault.folder}/{path}"
