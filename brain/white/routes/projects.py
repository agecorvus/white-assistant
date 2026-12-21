"""Workshop projects saved in the Obsidian vault."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query

from ..projects import ErrorProject
from .common import Context
from .schemas import ProjectNew

def add_routes(app: FastAPI, ctx: Context) -> None:
    cfg, white, protected = ctx.cfg, ctx.white, ctx.protected

    def projects():
        if not white().projects:
            raise HTTPException(503, "The vault is not connected")
        return white().projects

    def folder_project(name: str) -> str:
        folder = projects().search(name)
        if not folder:
            raise HTTPException(404, f"I don't have the project \"{name}\"")
        return folder

    @app.get("/api/projects", dependencies=protected)
    def list_projects():
        return projects().list_all()

    @app.get("/api/projects/{name}", dependencies=protected)
    def load_project(name: str, version: str | None = Query(None, max_length=20)):
        try:
            return projects().load(folder_project(name), version)
        except KeyError as exc:
            raise HTTPException(404, str(exc.args[0])) from exc

    @app.get("/api/projects/{name}/capture", dependencies=protected)
    def capture_project(name: str, version: str | None = Query(None, max_length=20)):
        import base64
        path = projects().capture(folder_project(name), version)
        if not path:
            raise HTTPException(404, "That project has no capture")
        return {"image": "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()}

    @app.post("/api/projects", dependencies=protected)
    def save_project(p: ProjectNew):
        if cfg.mode == "query":
            raise HTTPException(403, "Projects cannot be saved from here")
        try:
            r = projects().save(p.name, p.assembly, p.capture, p.note)
        except ErrorProject as exc:
            raise HTTPException(422, str(exc)) from exc
        white().log.note("save_project", "user", "panel",
                                 {"name": r["name"], "version": r["version"]}, r["status"])
        return r
