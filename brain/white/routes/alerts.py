"""Alerts and search in the notes of the vault."""
from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException, Query

from ..alerts import PRIORITIES, group_up
from .common import Context
from .schemas import Silence

def add_routes(app: FastAPI, ctx: Context) -> None:
    white, protected = ctx.white, ctx.protected
    only_control = ctx.only_control

    @app.get("/api/alerts", dependencies=protected)
    def alerts():
        return white().all_of_the_alerts()

    @app.get("/api/alerts/summary", dependencies=protected)
    def alerts_summary():
        listing = white().all_of_the_alerts()
        return {"silence": white().notifier.silence(), "groups": group_up(listing),
                "account": {p: sum(a["priority"] == p for a in listing) for p in PRIORITIES}}

    @app.get("/api/alerts/new_items", dependencies=protected)
    def alerts_new_items():
        """The ones that must pop up now (each one once)."""
        return white().notifier.new_items(white().all_of_the_alerts())

    @app.post("/api/alerts/silence", dependencies=protected + [Depends(only_control)])
    def alerts_silence(s: Silence):
        white().notifier.mute(s.minutes)
        white().log.note("silence_alerts", "user", "panel", {"minutes": s.minutes})
        return white().notifier.silence()

    # ---------- memory ----------

    @app.get("/api/notes/search", dependencies=protected)
    def search_notes(q: str = Query(min_length=2, max_length=200)):
        if not white().vault:
            raise HTTPException(503, "The vault is not connected")
        return white().vault.index.search(q, 8)

    # ---------- electronics workshop ----------
