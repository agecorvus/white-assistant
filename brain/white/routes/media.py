"""3D model library, downloads, White's voice and hearing."""
from __future__ import annotations

import os
import threading
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response

from ..startup import index_all_models
from .common import Context

def add_routes(app: FastAPI, ctx: Context) -> None:
    white, protected = ctx.white, ctx.protected
    only_control = ctx.only_control

    # ---------- 3D model library (library3d.py) ----------

    def library():
        b = getattr(white(), "library3d", None)
        if b is None:
            raise HTTPException(404, "The 3D library is not mounted (WHITE_MODELS3D)")
        return b

    @app.get("/api/models3d", dependencies=protected)
    def search_models(q: str = Query(min_length=1, max_length=200), category: str = "", n: int = 20):
        return {"models": library().search(q, max(1, min(n, 60)), category)}

    @app.get("/api/models3d/summary", dependencies=protected)
    def summary_models():
        return library().summary()

    @app.get("/api/models3d/{id_}", dependencies=protected)
    def sheet_model(id_: int):
        f = library().sheet(id_)
        if not f:
            raise HTTPException(404, "That model does not exist")
        return {k: v for k, v in f.items() if k != "lookup"}

    @app.get("/api/models3d/{id_}/file", dependencies=protected)
    def file_model(id_: int):
        path = library().file(id_)
        if path is None:
            raise HTTPException(404, "That model does not exist")
        kinds = {".glb": "model/gltf-binary", ".gltf": "model/gltf+json", ".stl": "model/stl", ".obj": "text/plain"}
        return FileResponse(path, media_type=kinds.get(path.suffix.lower(), "application/octet-stream"),
                            headers={"Cache-Control": "private, max-age=86400"})

    @app.get("/api/downloads", dependencies=protected + [Depends(only_control)])
    def listing_downloads():
        from ..downloads import DOWNLOADS
        root = Path(os.environ.get("WHITE_DOWNLOADS", "/app/downloads"))
        from ..downloads import path_done
        return {"downloads": [{"name": n, "description": d,
                               "has": bool(path_done(root, n)) if n == "usb" else (root / n).is_dir()}
                              for n, d in DOWNLOADS.items()]}

    @app.get("/api/downloads/{name}.zip", dependencies=protected + [Depends(only_control)])
    def download(name: str):
        from fastapi.responses import FileResponse
        from ..downloads import pack, path_done
        root = Path(os.environ.get("WHITE_DOWNLOADS", "/app/downloads"))
        done = path_done(root, name)
        if done:
            return FileResponse(done, media_type="application/zip", filename=f"white-{name}.zip",
                                headers={"Cache-Control": "no-store"})
        data = pack(root, name)
        if data is None:
            raise HTTPException(404, "That download does not exist (is it mounted in docker-compose?)")
        return Response(data, media_type="application/zip", headers={
            "Content-Disposition": f'attachment; filename="white-{name}.zip"', "Cache-Control": "no-store"})

    def _silent_if_idle() -> None:
        """When idle or off, White neither speaks nor listens (states.py)."""
        est = getattr(white(), "states", None)
        if est is not None and est.silence():
            raise HTTPException(503, f"White is {est.status()}: voice muted")

    @app.post("/api/voice", dependencies=protected)
    def server_voice(m: dict):
        """WAV audio with White's voice (Piper). 503 if there is no voice: the panel uses the browser's."""
        from .. import server_voice as vs
        _silent_if_idle()
        try:
            wav = vs.synthesize(str(m.get("text", "")))
        except vs.WithoutVoice as e:
            raise HTTPException(503, str(e))
        return Response(wav, media_type="audio/wav", headers={
            "Cache-Control": "no-store", "X-Voice": vs.status_voice()["current"] or ""})

    @app.get("/api/voice/status", dependencies=protected)
    def voice_status():
        """Voice check: the expected one, the one that sounded and how many times it changed by itself."""
        from .. import server_voice as vs
        return vs.status_voice()

    @app.post("/api/hear", dependencies=protected)
    async def hear(request: Request):
        """Text of an audio (raw body: webm, wav, mp4...) with Whisper. 503 if there is no model."""
        from .. import ear
        # Not muted when idle: otherwise "White, wake up" would never arrive. The satellite only
        # sends what carries the name.
        audio = await request.body()
        try:
            text = await run_in_threadpool(ear.transcribe, audio)
        except ear.WithoutEar as e:
            raise HTTPException(503, str(e))
        return {"text": text}

    @app.post("/api/models3d/reindex", dependencies=protected + [Depends(only_control)])
    def reindex_models():
        b = library()
        threading.Thread(target=index_all_models, args=(b, white().vault, True), daemon=True).start()
        return {"ok": True, "message": "Reindexing in the background."}
