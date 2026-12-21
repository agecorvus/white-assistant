"""Settings changed from the panel."""
from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException

from .common import Context

def add_routes(app: FastAPI, ctx: Context) -> None:
    cfg, white, protected = ctx.cfg, ctx.white, ctx.protected
    only_control = ctx.only_control

    def config_current() -> dict:
        from ..panel_settings import TONES, VOICES
        from ..ai_choice import MODES as MODES_AI
        from ..profiles import level_of
        j = white()
        j.refresh_settings()
        saved = j.settings.read()
        return {
            "values": {"name": cfg.name, "treatment": cfg.treatment, "tone": cfg.tone,
                        "voice": saved.get("voice", VOICES[0]), "sphere": saved.get("sphere", {}),
                        "silence": cfg.silence, "ai": cfg.ai_mode,
                        "limits": {p: {"daily": lim.daily, "monthly": lim.monthly} for p, lim in cfg.limits.items()}},
            "changed_in_panel": sorted(saved),
            "options": {"tones": list(TONES), "voices": list(VOICES), "ai": list(MODES_AI)},
            "tools": [
                {"name": h.name, "description": h.description, "control": h.control,
                 "confirm_of_series": h.confirm, "level": level_of(h),
                 "enabled": j.permissions.get(h.name, {}).get("enabled", True),
                 "confirm": h.confirm or bool(j.permissions.get(h.name, {}).get("confirm")),
                 "only_admin": level_of(h) == "admin" or bool(j.permissions.get(h.name, {}).get("only_admin"))}
                for h in sorted(j.tools.values(), key=lambda h: h.name)],
        }

    @app.get("/api/config", dependencies=protected)
    def see_config():
        return config_current()

    @app.put("/api/config", dependencies=protected + [Depends(only_control)])
    def change_config(changes: dict):
        from ..panel_settings import ErrorSettings
        j = white()
        try:
            j.settings.save(changes, j.tools)
        except ErrorSettings as exc:
            raise HTTPException(422, str(exc)) from exc
        j.refresh_settings()
        j.log.note("configuration", "user", "panel", changes, "changed: " + ", ".join(sorted(changes)))
        return config_current()

    @app.post("/api/config/reset", dependencies=protected + [Depends(only_control)])
    def reset_config():
        j = white()
        j.settings.reset()
        j.refresh_settings()
        j.log.note("configuration", "user", "panel", {}, "reset to what .env says")
        return config_current()
