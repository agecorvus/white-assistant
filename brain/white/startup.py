"""What happens when the brain starts: database, White and its background jobs."""
from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import __version__, circuits, config
from .agents import ReportsAgents
from .alerts import Notifier
from .conversation import Conversation
from .core import White
from .db import BaseData
from .devices import Devices
from .fleet import Fleet
from .ai_status import StatusAI
from .log import LogActions
from .memory import Vault
from .orchestrator import Orchestrator
from .pending_items import PendingItems
from .reminders import Reminders
from .spending import ControlSpending
from .strongbox import StrongboxStrong


def task_weekly(vault: Vault, spending: ControlSpending, stop: threading.Event) -> None:
    """Every Sunday from 21:00 it writes the weekly summary (only once)."""
    from .tools.memory import content_weekly
    while not stop.wait(600):
        now = vault.clock()
        if now.weekday() == 6 and now.hour >= 21:
            try:
                vault.write_weekly(content_weekly(vault, spending))
            except OSError as exc:
                print(f"I could not write the weekly summary: {exc}")


NOTE_CATALOG = "Workshop/Parts catalog.md"


def _note_catalog(vault: Vault | None, parts) -> None:
    """Copy of the catalog in the vault (80-White/Workshop), to read it from Obsidian."""
    if vault is None:
        return
    try:
        vault.rewrite(NOTE_CATALOG, parts.note_markdown())
    except OSError as exc:
        print(f"I could not write the catalog to the vault: {exc}")


def index_all_models(model_library, vault, force: bool = False) -> None:
    """Index of the 3D library and its notes in 80-White/Workshop/3D models/."""
    try:
        if force:
            model_library.index_all()
        else:
            model_library.index_all_if_needed()
        if vault is not None:
            for relative, text in model_library.notes().items():
                vault.rewrite("Workshop/" + relative, text)
    except Exception as exc:  # noqa: BLE001 - does not bring the startup down
        print(f"I could not index the 3D library: {exc}")


def _preload_voice(server_voice) -> None:
    try:
        server_voice.synthesize("Ready.")
    except Exception:   # without a model or without Piper: the panel uses the browser's voice
        pass


def lifespan_for(cfg: config.Config, client_claude=None):
    """Builds White on startup and closes it on shutdown."""

    @asynccontextmanager
    async def cycle(app: FastAPI):
        db = BaseData(cfg.dir_data / "white.sqlite3")
        # Parts catalog: seed into the database and from there to memory.
        parts = circuits.StoreParts(db)
        parts.load_seed()
        parts.apply()
        app.state.parts = parts
        def _alert_spending(text: str) -> None:
            """Spending alert at 80%: to Telegram (the panel sees it in /api/spending and in each answer)."""
            from . import telegram
            est = getattr(getattr(app.state, "white", None), "states", None)
            telegram.notify(f"⚠️ {text}", severe=False, silence=bool(est and est.silence()))
        spending = ControlSpending(cfg, db, to_notify=_alert_spending)
        log = LogActions(db, cfg.dir_data / "logs" / "actions.jsonl", cfg.zone_hourly)
        vault = None
        if cfg.dir_vault and cfg.dir_vault.is_dir():
            vault = Vault(cfg.dir_vault, cfg.folder_vault, cfg.dir_data, cfg.zone_hourly)
            _note_catalog(vault, parts)
        app.state.cfg = cfg
        app.state.white = White(
            cfg, spending, log,
            PendingItems(db, cfg.zone_hourly, cfg.minutes_pending),
            Conversation(db, cfg.zone_hourly),
            Orchestrator(cfg, spending, client_claude, StatusAI(db, cfg.zone_hourly)),
            ReportsAgents(db, cfg.zone_hourly,
                            devices=Devices(db, cfg.zone_hourly, cfg.network_lan, cfg.machines)),
            vault,
            parts,
            Fleet(db, cfg.zone_hourly),
            Notifier(db, cfg.zone_hourly, cfg.silence),
            Reminders(db, cfg.zone_hourly, cfg.machines),
            StrongboxStrong(cfg.dir_data, cfg.strongbox_key, cfg.zone_hourly, log),
        )
        # 3D model library: indexed in the background (it may take a while with thousands of
        # models).
        model_library = None
        if cfg.dir_models3d and cfg.dir_models3d.is_dir():
            from .library3d import Library3D
            model_library = Library3D(cfg.dir_models3d, cfg.dir_data)
            if cfg.mode == "full":
                threading.Thread(target=index_all_models, args=(model_library, vault), daemon=True).start()
        app.state.white.library3d = model_library
        # White looks at the screen (screen.py): state in memory, nothing seen is saved.
        from .screen import Screen
        app.state.white.screen = Screen(cfg.dir_data) if cfg.mode == "full" else None
        # Server camera (camera.py): only if a camera service is configured.
        from .camera import Camera
        url_camera = os.environ.get("WHITE_CAMERA", "")
        app.state.white.camera = (Camera(url_camera, cfg.token, cfg.dir_data)
                                   if url_camera and cfg.mode == "full" else None)
        # What White learns about the user ("remember that..."), fact_memory.py.
        from .fact_memory import MemoryFacts
        app.state.white.facts = MemoryFacts(db, vault, cfg.zone_hourly)
        # Jobs that were running at the restart become "interrupted".
        app.state.white.jobs.recover_to_start_up()
        # White's states (states.py): on, idle and off, saved on disk.
        from .states import States
        app.state.white.states = (States(cfg.dir_data, log, app.state.white.screen)
                                    if cfg.mode == "full" else None)
        stop = threading.Event()
        if vault and cfg.mode == "full":
            threading.Thread(target=task_weekly, args=(vault, spending, stop), daemon=True).start()
        if cfg.mode == "full":
            from . import telegram
            telegram.start_up(app.state.white, stop)
            # Preloaded voice: the first sentence after a restart does not take 5 s.
            from . import server_voice
            threading.Thread(target=lambda: _preload_voice(server_voice), daemon=True).start()
        log.purge(cfg.log_days)  # log retention
        log.note("boot", "system", "system", {"version": __version__, "mode": cfg.mode})
        yield
        stop.set()
        db.close()

    return cycle
