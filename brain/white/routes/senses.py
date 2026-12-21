"""Server camera, White's on/idle/off states and looking at the PC screen."""
from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from .common import Context

def add_routes(app: FastAPI, ctx: Context) -> None:
    white, protected = ctx.white, ctx.protected
    only_control = ctx.only_control
    agent_with_own_token = ctx.agent_with_own_token

    # ---------- server camera (camera.py) ---------- Only the administrator and only in the main
    # brain (never through the query tunnel).
    of_camera = protected + [Depends(only_control)]

    def the_camera():
        c = getattr(white(), "camera", None)
        if c is None:
            raise HTTPException(404, "There is no camera service")
        return c

    @app.get("/api/camera", dependencies=of_camera)
    def status_camera():
        from ..camera import WithoutCamera
        c = the_camera()
        try:
            lit = c.lit()
        except WithoutCamera:
            raise HTTPException(503, "The camera service does not answer")
        return {"lit": lit, "settings": c.settings()}

    @app.post("/api/camera", dependencies=of_camera)
    def put_camera(c: dict):
        r, _ = white().run("use_camera", {"turn_on": bool(c.get("turn_on"))}, "user", "panel")
        return {"text": r.text, "lit": bool((r.data or {}).get("camera"))}

    @app.post("/api/camera/settings", dependencies=of_camera)
    def adjust_camera(changes: dict):
        try:
            return the_camera().adjust(changes)
        except ValueError as e:
            raise HTTPException(422, str(e))

    @app.get("/api/camera/photo", dependencies=of_camera)
    def photo_camera():
        from ..camera import WithoutCamera
        try:
            photo = the_camera().photo()
        except WithoutCamera:
            raise HTTPException(503, "Camera off")
        return Response(photo, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    # ---------- White looks at the screen (screen.py) ---------- The PC agent (own token) sends
    # captures and heartbeats and can STOP, never start. Turning it on or off from the panel or by
    # voice goes with the administrator's token.

    def screen():
        p = getattr(white(), "screen", None)
        if p is None:
            raise HTTPException(404, "Screen watching only exists in the main brain")
        return p

    # ---------- White's states (states.py) ----------

    @app.get("/api/white/status", dependencies=protected)
    def status_white():
        e = getattr(white(), "states", None)
        if e is None:
            raise HTTPException(404, "States only exist in the main brain")
        return e.info()

    @app.post("/api/white/status", dependencies=protected + [Depends(only_control)])
    def change_status_white(c: dict):
        """For the tiny listening program and the panel. Turning off asks for confirmation as always."""
        target = str(c.get("status", ""))
        herr = {"on": "change_status", "idle": "change_status", "off": "turn_off_white"}.get(target)
        if not herr:
            raise HTTPException(422, "status: on, idle or off")
        params = {} if target == "off" else {"status": target}
        r, _ = white().run(herr, params, "user", "panel")
        e = getattr(white(), "states", None)
        return {"text": r.text, **(e.info() if e else {})}

    @app.get("/api/screen", dependencies=protected)
    def status_screen():
        return screen().status()

    @app.post("/api/screen/look", dependencies=protected + [Depends(only_control)])
    def look_screen(c: dict):
        r, _ = white().run("look_screen", {"look": bool(c.get("look"))}, "user", "panel")
        return {"text": r.text, **screen().status()}

    @app.post("/api/screen/capture")
    async def capture_screen(request: Request, who: str = Depends(agent_with_own_token)):
        image = await request.body()          # PNG in memory; it is not written to disk
        app_enabled = request.headers.get("x-app", "")[:60]
        return await run_in_threadpool(screen().receive, who, image, app_enabled)

    @app.post("/api/screen/heartbeat")
    def heartbeat_screen(c: dict, who: str = Depends(agent_with_own_token)):
        return screen().beat(who, str(c.get("pause", ""))[:20])

    @app.post("/api/screen/stop")
    def stop_screen(who: str = Depends(agent_with_own_token)):
        """Hotkey or click on the PC indicator: it stops looking at once."""
        screen().put(False)
        white().log.note("look_screen", who, "agent", {"look": False}, "stopped from the PC")
        return screen().status()
