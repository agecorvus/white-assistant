"""Agents on other computers: signature, tokens, reports, tasks and updates."""
from __future__ import annotations

import os
import time
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request

from ..agents import ErrorReport
from ..auth import emit_ticket
from ..fleet import ErrorTask
from .common import Context
from .schemas import PermissionTerminal, Report, ResultTask

def add_routes(app: FastAPI, ctx: Context) -> None:
    white, protected = ctx.white, ctx.protected
    only_control = ctx.only_control
    agent_current, agent_with_own_token = ctx.agent_current, ctx.agent_with_own_token

    @app.post("/api/agents/report")
    def receive_report(i: Report, request: Request, who: str = Depends(agent_current)):
        fleet = white().fleet
        if who != "*" and who != i.machine:
            raise HTTPException(403, "That token belongs to another machine")
        if who == "*" and fleet.has_token(i.machine):
            raise HTTPException(403, "This machine has its own token: use it")
        try:
            alerts = white().agents.save(i.machine, i.report)
        except ErrorReport as exc:
            raise HTTPException(422, str(exc)) from exc
        fleet.record(i.machine, i.log, request.client.host if request.client else "")
        tasks = fleet.collect(i.machine) if who != "*" else []
        return {"ok": True, "alerts": alerts, "tasks": tasks}

    @app.post("/api/agents/ticket")
    def ticket_for_panel(who: str = Depends(agent_with_own_token)):
        """The PC agent asks for a ticket to open the panel already logged in."""
        return {"ticket": emit_ticket()}

    @app.get("/api/agents/tasks")
    def tasks_of_agent(wait: int = 0, who: str = Depends(agent_with_own_token)):
        # Long polling: with `wait` the brain holds the request until there is a task (25 s at
        # most), so an order reaches the agent in under a second without it asking all the time.
        end = time.monotonic() + max(0, min(wait, 25))
        while True:
            tasks = white().fleet.collect(who)
            if tasks or time.monotonic() >= end:
                return {"tasks": tasks}
            time.sleep(0.3)

    @app.post("/api/agents/tasks/{id_}/result")
    def result_task(id_: int, r: ResultTask, who: str = Depends(agent_with_own_token)):
        if not white().fleet.result(who, id_, r.ok, r.output):
            raise HTTPException(404, "That task is not for this machine or has already finished")
        t = white().fleet.task(id_)
        white().log.note("result_task_agent", who, "agent",
                                 {"id": id_, "action": t["action"], "trial": t["trial"]},
                                 r.output[:300], r.ok)
        return {"ok": True}

    @app.get("/api/agents/software/windows")
    def software_agent_windows(_who: str = Depends(agent_current)):
        """Latest version of the Windows agent, so that it updates itself (only code, never config)."""
        import hashlib
        import re as _re
        f = Path(os.environ.get("WHITE_DOWNLOADS", "/app/downloads")) / "windows_agent" / "windows_agent.py"
        if f.is_symlink() or not f.is_file():
            raise HTTPException(404, "There is no version of the Windows agent to download")
        data = f.read_bytes()
        m = _re.search(rb'^VERSION = "([^"]+)"', data, _re.M)
        return {"version": m.group(1).decode() if m else "",
                "sha256": hashlib.sha256(data).hexdigest(), "code": data.decode("utf-8")}

    @app.get("/api/agents", dependencies=protected)
    def agents():
        return white().agents.all_of()

    @app.get("/api/agents/log", dependencies=protected)
    def log_agents():
        return white().fleet.log()

    @app.post("/api/agents/{machine}/token", dependencies=protected + [Depends(only_control)])
    def token_agent(machine: str):
        try:
            token = white().fleet.new_token(machine)
        except ErrorTask as exc:
            raise HTTPException(422, str(exc)) from exc
        white().log.note("token_agent", "user", "panel", {"machine": machine}, "new token generated")
        return {"machine": machine, "token": token,
                "alert": "Copy it now into the agent's AGENT_TOKEN: it will not be shown again."}

    @app.post("/api/agents/{machine}/terminal", dependencies=protected + [Depends(only_control)])
    def agent_terminal(machine: str, p: PermissionTerminal):
        try:
            white().fleet.allow_terminal(machine, p.allow)
        except ErrorTask as exc:
            raise HTTPException(404, str(exc)) from exc
        white().log.note("permission_terminal", "user", "panel", {"machine": machine, "allow": p.allow})
        return {"machine": machine, "terminal": p.allow}
