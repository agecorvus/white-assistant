"""Tasks, reminders, context, strongbox and the home network."""
from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException

from ..devices import ErrorDevice
from ..reminders import ErrorReminder
from ..strongbox import ErrorStrongbox
from .common import Context
from .schemas import Event, Know

def add_routes(app: FastAPI, ctx: Context) -> None:
    cfg, white, protected = ctx.cfg, ctx.white, ctx.protected
    only_control = ctx.only_control

    @app.get("/api/tasks", dependencies=protected)
    def tasks(n: int = 30):
        return white().fleet.latest(max(1, min(n, 200)))

    @app.get("/api/reminders", dependencies=protected)
    def reminders():
        return white().reminders.active()

    @app.post("/api/reminders/{id_}/remove", dependencies=protected + [Depends(only_control)])
    def remove_reminder(id_: int):
        try:
            r = white().reminders.remove(id_)
        except ErrorReminder as exc:
            raise HTTPException(404, str(exc)) from exc
        white().log.note("remove_reminder", "user", "panel", {"id": id_}, r["text"])
        return r

    @app.post("/api/context", dependencies=protected)
    def context(e: Event):
        """The panel tells what the user does (opening the workshop...) for the reminders."""
        return {"reminders": white().context(e.event)}

    @app.get("/api/strongbox", dependencies=protected)
    def strongbox():
        """Only names, user and purpose; never the secret."""
        c = white().strongbox
        if not c or not c.configured:
            return {"configured": False, "inputs": []}
        try:
            return {"configured": True, "inputs": c.listing()}
        except ErrorStrongbox as exc:
            raise HTTPException(500, str(exc)) from exc

    @app.get("/api/network/devices", dependencies=protected)
    def network_devices():
        d = white().agents.devices
        training, end = d.training()
        return {"training": training, "end_learning": end, "devices": d.listing()}

    @app.post("/api/network/devices/{who}", dependencies=protected + [Depends(only_control)])
    def name_device(who: str, c: Know):
        try:
            d = white().agents.devices.know(who, c.name)
        except ErrorDevice as exc:
            raise HTTPException(422, str(exc)) from exc
        white().log.note("name_device", "user", "panel", {"mac": d["mac"], "name": d["name"]})
        return d

    @app.get("/api/network/mapping", dependencies=protected)
    def network_map():
        return white().fleet.mapping(cfg.machines, white().agents.all_of())
