"""Part of White: confirming, trying out and cancelling delicate actions."""
from __future__ import annotations

from .tools import Tool, Result


class Confirmations:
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
