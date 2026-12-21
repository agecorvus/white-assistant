"""Token and spending control for the AI APIs.

Rules:
- Before calling an API, `authorize()` is asked. If the spending of the day or
  month has already reached the limit, the call is blocked.
- Past the warning percentage (80% by default) a notice is returned so White can
  say it.
- After each call the real usage is noted with `register()`.
- Requests asking for more tokens than the per-request limit are trimmed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .config import PROVIDERS, Config
from .db import BaseData


@dataclass
class Authorization:
    allowed: bool
    max_tokens: int          # output tokens that may be requested
    alert: str = ""          # text for the user when getting close to the limit
    reason: str = ""         # why it is blocked
    alternative: str = ""    # if blocked: "gemini" (cheaper) or "rules"


# Anthropic prompt cache: reading costs a fraction of the input price (0.05 on Opus 5.5 and Sonnet
# 5.5; 0.1 on the rest) and writing it (5-minute cache) costs 1.25 times.
FACTOR_READING = {"claude-opus-5-5": 0.05, "claude-sonnet-5-5": 0.05}
FACTOR_WRITING = 1.25


class ControlSpending:
    def __init__(self, cfg: Config, db: BaseData, clock=None, to_notify=None):
        self.cfg = cfg
        self.db = db
        # `on_notify(text)` is called ONCE per provider and period when the warning percentage is
        # passed (Telegram and panel).
        self.to_notify = to_notify
        # The clock can be injected in the tests.
        self._clock = clock or (lambda: datetime.now(ZoneInfo(cfg.zone_hourly)))

    # ---------- calculation ----------

    def cost(self, model: str, tokens_in: int, tokens_out: int,
              cache_seen_ids: int = 0, cache_written: int = 0) -> float:
        """Cost in dollars. A model without a known price counts as expensive
        (the price of the dearest model in the table) so as not to underestimate.

        `tokens_in` is the total input; of those, `cache_read` came from the cache
        (much cheaper) and `cache_written` were stored in it (25% dearer, once)."""
        if model in self.cfg.prices:
            p_in, p_out = self.cfg.prices[model]
        else:
            p_in = max(p[0] for p in self.cfg.prices.values())
            p_out = max(p[1] for p in self.cfg.prices.values())
        regular = max(tokens_in - cache_seen_ids - cache_written, 0)
        input = (regular + cache_seen_ids * FACTOR_READING.get(model, 0.1)
                   + cache_written * FACTOR_WRITING)
        return (input * p_in + tokens_out * p_out) / 1_000_000

    def spent(self, provider: str, period: str) -> float:
        """period: "day" or "month". Returns dollars spent."""
        now = self._clock()
        column, value = (
            ("day", now.strftime("%Y-%m-%d"))
            if period == "day"
            else ("month", now.strftime("%Y-%m"))
        )
        with self.db.cursor() as cur:
            cur.execute(
                f"SELECT COALESCE(SUM(cost_usd), 0) FROM usage_api "
                f"WHERE provider = ? AND {column} = ?",
                (provider, value),
            )
            return float(cur.fetchone()[0])

    def between(self, since: str, until: str) -> dict[str, float]:
        """Dollars per provider between two days YYYY-MM-DD (both included)."""
        with self.db.cursor() as cur:
            rows = cur.execute(
                "SELECT provider, SUM(cost_usd), SUM(tokens_in + tokens_out) FROM usage_api "
                "WHERE day BETWEEN ? AND ? GROUP BY provider", (since, until)).fetchall()
        return {f[0]: {"usd": round(float(f[1]), 4), "tokens": int(f[2])} for f in rows}

    def _notify_once(self, provider: str, period: str, text: str) -> None:
        """Warns only the first time the threshold is passed in the day or month."""
        now = self._clock()
        stamp = now.strftime("%Y-%m-%d" if period == "day" else "%Y-%m")
        key = f"alert_spending:{provider}:{period}:{stamp}"
        with self.db.cursor() as cur:
            ya = cur.execute("SELECT 1 FROM settings WHERE key = ?", (key,)).fetchone()
            if ya:
                return
            cur.execute("INSERT INTO settings (key, value) VALUES (?, ?)", (key, "1"))
        if self.to_notify:
            try:
                self.to_notify(text)
            except Exception:  # a failure while notifying must never cut the answer
                pass

    def _alternative(self, provider: str) -> str:
        """What to use when `provider` is blocked: Gemini if possible, otherwise rules."""
        if provider != "gemini" and self.cfg.provider_active("gemini"):
            lim = self.cfg.limits["gemini"]
            if (self.spent("gemini", "day") < lim.daily
                    and self.spent("gemini", "month") < lim.monthly):
                return "gemini"
        return "rules"

    # ---------- before and after each call ----------

    def authorize(self, provider: str, max_tokens_orders: int | None = None) -> Authorization:
        if provider not in PROVIDERS:
            return Authorization(False, 0, reason=f"Unknown provider: {provider}")
        if not self.cfg.provider_active(provider):
            return Authorization(
                False, 0, reason=f"{provider} is not configured (the API key is missing)."
            )

        limits = self.cfg.limits[provider]
        day = self.spent(provider, "day")
        month = self.spent(provider, "month")

        if month >= limits.monthly:
            return Authorization(
                False, 0,
                reason=f"Monthly limit of {provider} reached "
                f"(${month:.2f} of ${limits.monthly:.2f}). I stop here.",
                alternative=self._alternative(provider),
            )
        if day >= limits.daily:
            return Authorization(
                False, 0,
                reason=f"Daily limit of {provider} reached "
                f"(${day:.2f} of ${limits.daily:.2f}). I'll carry on tomorrow.",
                alternative=self._alternative(provider),
            )

        cap = self.cfg.limit_tokens_request
        max_tokens = min(max_tokens_orders or cap, cap)

        alert = ""
        threshold = self.cfg.alert_percent / 100
        if month >= limits.monthly * threshold:
            alert = (
                f"Warning: you have used ${month:.2f} of ${limits.monthly:.2f} "
                f"this month on {provider}."
            )
            self._notify_once(provider, "month", alert)
        elif day >= limits.daily * threshold:
            alert = (
                f"Warning: you have used ${day:.2f} of ${limits.daily:.2f} "
                f"today on {provider}."
            )
            self._notify_once(provider, "day", alert)
        return Authorization(True, max_tokens, alert=alert)

    def record(
        self, provider: str, model: str, tokens_in: int, tokens_out: int, reason: str = "",
        cache_seen_ids: int = 0, cache_written: int = 0,
    ) -> float:
        """Notes a call already made. Returns its cost in dollars."""
        now = self._clock()
        cost = self.cost(model, tokens_in, tokens_out, cache_seen_ids, cache_written)
        with self.db.cursor() as cur:
            cur.execute(
                "INSERT INTO usage_api (ts, day, month, provider, model, tokens_in, "
                "tokens_out, cost_usd, reason) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    now.isoformat(timespec="seconds"),
                    now.strftime("%Y-%m-%d"),
                    now.strftime("%Y-%m"),
                    provider, model, tokens_in, tokens_out, cost, reason,
                ),
            )
        return cost

    # ---------- query ----------

    def by_day(self, days: int = 30) -> list[dict]:
        """Spending per day and provider (for the log chart), from oldest to newest."""
        since = (self._clock() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
        with self.db.cursor() as cur:
            cur.execute(
                "SELECT day, provider, COUNT(*) AS calls, SUM(tokens_in) AS tokens_in, "
                "SUM(tokens_out) AS tokens_out, ROUND(SUM(cost_usd), 5) AS cost_usd "
                "FROM usage_api WHERE day >= ? GROUP BY day, provider ORDER BY day", (since,))
            return [dict(f) for f in cur.fetchall()]

    def latest(self, n: int = 30) -> list[dict]:
        """Latest AI calls: time, model, tokens, cost and the question (in `reason`)."""
        with self.db.cursor() as cur:
            cur.execute("SELECT ts, provider, model, tokens_in, tokens_out, cost_usd, reason "
                        "FROM usage_api ORDER BY id DESC LIMIT ?", (n,))
            return [dict(f) for f in cur.fetchall()]

    def summary(self) -> dict:
        """Spending of the day and month per provider, with its limits."""
        data = {}
        for p in PROVIDERS:
            lim = self.cfg.limits[p]
            data[p] = {
                "active": self.cfg.provider_active(p),
                "today_usd": round(self.spent(p, "day"), 4),
                "month_usd": round(self.spent(p, "month"), 4),
                "limit_daily_usd": lim.daily,
                "limit_monthly_usd": lim.monthly,
            }
        return data

    def alerts(self) -> list[dict]:
        """Alerts for the panel and Telegram: each active provider past the warning (80%) or the limit.
        Each provider goes separately: Gemini running out does not affect Claude."""
        names = {"claude": "Claude", "gemini": "Gemini", "gpt": "GPT"}
        listing = []
        for p in PROVIDERS:
            if not self.cfg.provider_active(p):
                continue
            a = self.authorize(p, 1)
            if not a.allowed:
                listing.append({"machine": f"IA {names[p]}", "level": "alert", "priority": "important",
                              "message": f"{a.reason} Meanwhile another AI or the rules answer."})
            elif a.alert:
                listing.append({"machine": f"IA {names[p]}", "level": "alert", "priority": "info",
                              "message": a.alert})
        return listing

    def summary_text(self) -> str:
        """Short sentence for "how much have I spent this month?"."""
        portions = []
        for p, d in self.summary().items():
            name = {"claude": "Claude", "gemini": "Gemini", "gpt": "GPT"}[p]
            if not d["active"] and d["month_usd"] == 0:
                portions.append(f"{name}: not configured")
            else:
                portions.append(
                    f"{name}: ${d['month_usd']:.2f} of ${d['limit_monthly_usd']:.2f}"
                )
        return "This month you have used " + "; ".join(portions) + "."
