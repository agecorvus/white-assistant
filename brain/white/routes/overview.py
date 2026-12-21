"""Lights, report, machines, spending, pending actions, welcome screen and log."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException

from .. import daily_report, lights
from ..tools import machines as machines_mod
from .common import Context

def add_routes(app: FastAPI, ctx: Context) -> None:
    cfg, white, protected = ctx.cfg, ctx.white, ctx.protected

    @app.get("/api/lights", dependencies=protected)
    def lights_api(simulated: bool = False):
        """Green/amber/red cards per machine. `simulated=1` returns sample data."""
        if simulated:
            return {"machines": lights.demo(), "simulated": True}
        j = white()
        reports = j.agents.all_of() if j.agents else {}
        return {"machines": lights.cards(cfg.machines, machines_mod.measure(cfg.machines), reports, j.log),
                "simulated": False}

    @app.get("/api/report", dependencies=protected)
    def report_api(save: bool = False):
        """Report of the day (10 lines at most). `save=1` leaves it in 80-White/reports/."""
        j = white()
        inf = daily_report.generate(j, cfg)
        inf["saved_in"] = daily_report.save(j, inf) if save else None
        return inf

    @app.get("/api/machines", dependencies=protected)
    def machines():
        res, _ = white().run("machines_status", {}, "panel", "panel")
        return {"text": res.text, **res.data}

    @app.get("/api/spending", dependencies=protected)
    def spending():
        g = white().spending
        return {"summary": g.summary(), "text": g.summary_text()}

    @app.get("/api/pending_items", dependencies=protected)
    def pending_items():
        return white().pending_items.open_ones()

    @app.post("/api/pending_items/{id_}/confirm", dependencies=protected)
    def confirm(id_: int):
        if cfg.mode == "query":
            raise HTTPException(403, "Actions cannot be confirmed from here")
        res = white().confirm(id_, "user", "panel")
        white().conversation.note("white", res.text, "panel", "confirmation")
        return {"text": res.text, "ok": res.ok, "data": res.data}

    @app.post("/api/pending_items/{id_}/cancel", dependencies=protected)
    def cancel(id_: int):
        res = white().cancel(id_, "user", "panel")
        white().conversation.note("white", res.text, "panel", "confirmation")
        return {"text": res.text, "ok": res.ok}

    @app.get("/api/welcome", dependencies=protected)
    def see_welcome():
        from .. import welcome
        j = white()
        steps = welcome.check(j)
        return {"first_time": not welcome.view(j.log.db), "steps": steps,
                "following": welcome.following(steps)}

    @app.post("/api/welcome/view", dependencies=protected)
    def welcome_view():
        from .. import welcome
        welcome.mark_view(white().log.db, datetime.now(ZoneInfo(cfg.zone_hourly)).isoformat(timespec="seconds"))
        return {"ok": True}

    @app.get("/api/log", dependencies=protected)
    def log(n: int = 100, errors: bool = False, q: str = "", before: int | None = None, days: int = 30):
        """Log screen: actions (with filter), spending per day and today's errors."""
        j = white()
        today = datetime.now(ZoneInfo(cfg.zone_hourly)).strftime("%Y-%m-%d")
        return {
            "actions": j.log.search(max(1, min(n, 500)), errors, q.strip()[:100], before),
            "errors_today": j.log.errors_since(today),
            "spending_days": j.spending.by_day(max(1, min(days, 120))),
            "spending": j.spending.summary(),
            "calls_ai": j.spending.latest(30),
        }

    @app.post("/api/log/{id_}/undo", dependencies=protected)
    def log_undo(id_: int):
        """Undoes a reversible action from the log screen."""
        j = white()
        with j.log.db.cursor() as cur:
            f = cur.execute("SELECT id_undo FROM actions WHERE id = ?", (id_,)).fetchone()
        if not f or not f["id_undo"]:
            raise HTTPException(404, "That action cannot be undone.")
        ok, text = j.undo.apply(j._ctx("user", "panel"), int(f["id_undo"]))
        j.log.note("undo", "user", "panel", {"action": id_}, text, ok)
        return {"ok": ok, "text": text}

    @app.get("/api/actions", dependencies=protected)
    def actions(n: int = 50):
        return white().log.latest(max(1, min(n, 500)))
