"""White's brain: builds the web application.

The routes are in `routes/` (one file per topic) and the startup in `startup.py`.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from . import __version__, config, mask, routes
from .startup import lifespan_for

# Security headers for the panel: no third-party scripts, no iframes.
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; media-src 'self' blob: data:; style-src 'self'; script-src 'self' 'wasm-unsafe-eval'; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}

def create_app(cfg: config.Config | None = None, client_claude=None,
              dir_panel: Path | None = None) -> FastAPI:
    cfg = cfg or config.load()
    dir_panel = dir_panel or Path(__file__).resolve().parent.parent / "panel"

    # No public interactive documentation: less exposed surface.
    app = FastAPI(title="White", version=__version__, lifespan=lifespan_for(cfg, client_claude),
                  docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def headers(request: Request, following):
        answer = await following(request)
        for k, v in HEADERS.items():
            answer.headers.setdefault(k, v)
        # Panel: the browser always asks whether there is a new version (with the ETag, nothing is
        # downloaded if it did not change). Otherwise an update could mix old and new JS files.
        if not request.url.path.startswith("/api/"):
            answer.headers.setdefault("Cache-Control", "no-cache")
        return answer

    routes.add_all(app, routes.Context(app, cfg))

    # The panel goes last so that it does not hide the API routes.
    if dir_panel.is_dir():
        app.mount("/", StaticFiles(directory=dir_panel, html=True), name="panel")

    return app


def app_from_environment() -> FastAPI:
    """uvicorn's entry point (--factory)."""
    mask.install_in_logs()  # no secret goes out in the logs
    return create_app()
