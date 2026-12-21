"""Electronics workshop: catalog, guides, parts, validation and code."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query

from .. import circuits
from .common import Context
from .schemas import Assembly, Compatibility

def add_routes(app: FastAPI, ctx: Context) -> None:
    cfg, protected = ctx.cfg, ctx.protected

    @app.get("/api/circuits/catalog", dependencies=protected)
    def catalog():
        return circuits.catalog()

    @app.get("/api/circuits/guides", dependencies=protected)
    def guides():
        return [{"name": n, "title": g["title"]} for n, g in circuits.GUIDES.items()]

    @app.get("/api/circuits/guides/{name}", dependencies=protected)
    def guide(name: str):
        if name not in circuits.GUIDES:
            raise HTTPException(404, "That guide does not exist")
        return circuits.GUIDES[name]

    @app.get("/api/circuits/parts/search", dependencies=protected)
    def search_part(q: str = Query(min_length=1, max_length=200)):
        """By name (one part) or else by function (several candidates)."""
        kind = circuits.finder.by_name(q)
        if kind:
            return {"part": kind, "alternatives": [circuits.finder.sheet_short(circuits.MODELS[kind])]}
        return {"part": None, "alternatives": circuits.finder.by_function(q, maximum=5)}

    @app.post("/api/circuits/parts", dependencies=protected)
    def save_part(sheet: dict):
        """Adds a part to the catalog. It enters as "not verified" unless stated otherwise."""
        if cfg.mode == "query":
            raise HTTPException(403, "The catalog cannot be changed from here")
        origin = sheet.pop("origin", "user")
        try:
            model = circuits.sheet_fresh(sheet)  # box and pins in a row when not given
            app.state.parts.save(model, origin)
        except (TypeError, ValueError, KeyError) as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"ok": True, "kind": model.kind, "verified": model.verified}

    @app.post("/api/circuits/parts/{kind}/verify", dependencies=protected)
    def verify_part(kind: str):
        """The user approves a part (panel button: that is the confirmation)."""
        if cfg.mode == "query":
            raise HTTPException(403, "The catalog cannot be changed from here")
        try:
            m = app.state.parts.verify(kind)
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc
        app.state.white.log.note("verify_part", "user", "panel", {"kind": kind}, "verified")
        return {"ok": True, "kind": m.kind, "verified": True}

    @app.post("/api/circuits/compatibility", dependencies=protected)
    def compatibility(c: Compatibility):
        if c.kind not in circuits.MODELS:
            raise HTTPException(404, "I don't know that part")
        return {"alerts": circuits.finder.compatibility(c.kind, c.boards)}

    @app.post("/api/circuits/validate", dependencies=protected)
    def validate_assembly(m: Assembly):
        try:
            return circuits.validate(m.parts, m.wires)
        except circuits.ErrorAssembly as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/api/circuits/code", dependencies=protected)
    def code_assembly(m: Assembly):
        try:
            return circuits.generate_code(m.parts, m.wires)
        except circuits.ErrorAssembly as exc:
            raise HTTPException(422, str(exc)) from exc

    # ---------- workshop projects (Obsidian vault) ----------
