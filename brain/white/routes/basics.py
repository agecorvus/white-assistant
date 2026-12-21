"""Health, login ticket, status, the chat itself and its history."""
from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException, Request

from .. import __version__, config
from ..auth import note_denied, redeem_ticket, profile_current
from .common import Context
from .schemas import Message

def add_routes(app: FastAPI, ctx: Context) -> None:
    cfg, white, protected = ctx.cfg, ctx.white, ctx.protected

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.post("/api/ticket/redeem")
    async def redeem_ticket_panel(request: Request):
        """Exchanges a single-use ticket (120 s) for the panel token. The only route, with
        /health, without a token: the PC agent issues the ticket with its own token."""
        try:
            ticket = str((await request.json()).get("ticket", ""))
        except Exception:
            ticket = ""
        if cfg.mode == "query":
            raise HTTPException(403, "Tickets go to the main brain")
        r = redeem_ticket(ticket)
        if r is None:
            note_denied(request, "too many failed tickets", 429)
            raise HTTPException(429, "Too many attempts")
        if not r:
            note_denied(request, "invalid ticket")
            raise HTTPException(401, "Invalid or expired ticket")
        return {"token": cfg.token}

    @app.get("/api/status", dependencies=protected)
    def status():
        return {
            "version": __version__,
            "mode": cfg.mode,
            "treatment": cfg.treatment,
            "name": cfg.name,
            "providers": {p: cfg.provider_active(p) for p in config.PROVIDERS},
            "model_claude": cfg.claude_model,
            "ai_mode": cfg.ai_mode,
        }

    @app.post("/api/message")
    def message(m: Message, profile: tuple[str, str] = Depends(profile_current)):
        # The only route for the family (profiles.py); the rest demands the administrator's token.
        r = white().message(m.text, m.channel, profile[1], m.ai)
        return {"text": r.text, "via": r.via, "tokens": r.tokens,
                "cost_usd": round(r.cost_usd, 5), "alert": r.alert,
                "pending_items": r.pending_items, "data": r.data}

    @app.get("/api/history", dependencies=protected)
    def history(n: int = 50):
        return white().conversation.latest(max(1, min(n, 200)))
