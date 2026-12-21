"""White's brain API (FastAPI)."""

from __future__ import annotations

import os
import time
import threading
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, circuits, config, mask
from .agents import ErrorReport, ReportsAgents
from .strongbox import StrongboxStrong, ErrorStrongbox
from .devices import Devices, ErrorDevice
from .reminders import ErrorReminder, Reminders
from .alerts import PRIORITIES, Notifier, group_up
from .fleet import ErrorTask, Fleet
from .signature import Verifier
from .auth import (note_denied, redeem_ticket, emit_ticket, require_token, extract_token,
                   profile_current)
from .conversation import Conversation
from .db import BaseData
from .spending import ControlSpending
from .memory import Vault
from .core import White
from .ai_status import StatusAI
from .orchestrator import Orchestrator
from .pending_items import PendingItems
from .projects import ErrorProject
from . import lights
from . import daily_report
from .tools import machines as machines_mod
from .log import LogActions

# Security headers for the panel: no third-party scripts, no iframes.
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; media-src 'self' blob: data:; style-src 'self'; script-src 'self'; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}


class Assembly(BaseModel):
    parts: dict[str, str]
    wires: list[tuple[str, str]] = Field(default_factory=list, max_length=500)


class Compatibility(BaseModel):
    kind: str = Field(min_length=1, max_length=60)
    boards: list[str] = Field(default_factory=list, max_length=20)


class Event(BaseModel):
    event: str = Field(min_length=1, max_length=120)


class Know(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class Report(BaseModel):
    machine: str = Field(min_length=1, max_length=40)
    report: dict
    log: dict | None = None   # {system, capacities, version}


class ResultTask(BaseModel):
    ok: bool
    output: str = Field(default="", max_length=20_000)


class Silence(BaseModel):
    minutes: int = Field(ge=0, le=24 * 60)


class PermissionTerminal(BaseModel):
    allow: bool


class ProjectNew(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    assembly: dict
    capture: str = Field(default="", max_length=5_000_000)  # data:image/png;base64,...
    note: str = Field(default="", max_length=500)


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    channel: str = Field(default="api", pattern="^(panel|telegram|voice|api)$")
    ai: str | None = Field(default=None, pattern="^(auto|gemini|quick|medium|powerful)$")  # ai_choice.py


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


def _index_all_models(model_library, vault, force: bool = False) -> None:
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


def create_app(cfg: config.Config | None = None, client_claude=None,
              dir_panel: Path | None = None) -> FastAPI:
    cfg = cfg or config.load()
    dir_panel = dir_panel or Path(__file__).resolve().parent.parent / "panel"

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
                threading.Thread(target=_index_all_models, args=(model_library, vault), daemon=True).start()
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

    # No public interactive documentation: less exposed surface.
    app = FastAPI(title="White", version=__version__, lifespan=cycle,
                  docs_url=None, redoc_url=None, openapi_url=None)
    protected = [Depends(require_token)]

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

    def white() -> White:
        return app.state.white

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

    @app.get("/api/lights", dependencies=protected)
    def lights_api(simulated: bool = False):
        """Green/amber/red cards per machine. `simulated=1` returns sample data."""
        if simulated:
            return {"machines": lights.demo(), "simulated": True}
        j = white()
        reports = j.agents.all_of() if j.agents else {}
        return {"machines": lights.cards(cfg.machines, machines_mod.measure(cfg.machines), reports, j.log),
                "simulated": False}

    @app.get("/api/report", dependencies=protected)
    def report_api(save: bool = False):
        """Report of the day (10 lines at most). `save=1` leaves it in 80-White/reports/."""
        j = white()
        inf = daily_report.generate(j, cfg)
        inf["saved_in"] = daily_report.save(j, inf) if save else None
        return inf

    @app.get("/api/machines", dependencies=protected)
    def machines():
        res, _ = white().run("machines_status", {}, "panel", "panel")
        return {"text": res.text, **res.data}

    @app.get("/api/spending", dependencies=protected)
    def spending():
        g = white().spending
        return {"summary": g.summary(), "text": g.summary_text()}

    @app.get("/api/pending_items", dependencies=protected)
    def pending_items():
        return white().pending_items.open_ones()

    @app.post("/api/pending_items/{id_}/confirm", dependencies=protected)
    def confirm(id_: int):
        if cfg.mode == "query":
            raise HTTPException(403, "Actions cannot be confirmed from here")
        res = white().confirm(id_, "user", "panel")
        white().conversation.note("white", res.text, "panel", "confirmation")
        return {"text": res.text, "ok": res.ok, "data": res.data}

    @app.post("/api/pending_items/{id_}/cancel", dependencies=protected)
    def cancel(id_: int):
        res = white().cancel(id_, "user", "panel")
        white().conversation.note("white", res.text, "panel", "confirmation")
        return {"text": res.text, "ok": res.ok}

    @app.get("/api/welcome", dependencies=protected)
    def see_welcome():
        from . import welcome
        j = white()
        steps = welcome.check(j)
        return {"first_time": not welcome.view(j.log.db), "steps": steps,
                "following": welcome.following(steps)}

    @app.post("/api/welcome/view", dependencies=protected)
    def welcome_view():
        from . import welcome
        welcome.mark_view(white().log.db, datetime.now(ZoneInfo(cfg.zone_hourly)).isoformat(timespec="seconds"))
        return {"ok": True}

    @app.get("/api/log", dependencies=protected)
    def log(n: int = 100, errors: bool = False, q: str = "", before: int | None = None, days: int = 30):
        """Log screen: actions (with filter), spending per day and today's errors."""
        j = white()
        today = datetime.now(ZoneInfo(cfg.zone_hourly)).strftime("%Y-%m-%d")
        return {
            "actions": j.log.search(max(1, min(n, 500)), errors, q.strip()[:100], before),
            "errors_today": j.log.errors_since(today),
            "spending_days": j.spending.by_day(max(1, min(days, 120))),
            "spending": j.spending.summary(),
            "calls_ai": j.spending.latest(30),
        }

    @app.post("/api/log/{id_}/undo", dependencies=protected)
    def log_undo(id_: int):
        """Undoes a reversible action from the log screen."""
        j = white()
        with j.log.db.cursor() as cur:
            f = cur.execute("SELECT id_undo FROM actions WHERE id = ?", (id_,)).fetchone()
        if not f or not f["id_undo"]:
            raise HTTPException(404, "That action cannot be undone.")
        ok, text = j.undo.apply(j._ctx("user", "panel"), int(f["id_undo"]))
        j.log.note("undo", "user", "panel", {"action": id_}, text, ok)
        return {"ok": ok, "text": text}

    @app.get("/api/actions", dependencies=protected)
    def actions(n: int = 50):
        return white().log.latest(max(1, min(n, 500)))

    # ---------- status agents ----------

    verifier = Verifier()

    async def signature_agent(request: Request) -> None:
        """HMAC signature with a 60 s window. Without headers it is only demanded if AGENT_SIGNATURE_MANDATORY."""
        stamp, signature = request.headers.get("x-stamp"), request.headers.get("x-signature")
        if not stamp and not signature:
            if cfg.signature_mandatory:
                note_denied(request, "agent request without a signature")
                raise HTTPException(401, "The request signature is missing")
            return
        reason = verifier.check(extract_token(request), stamp or "", signature or "", request.method,
                                       request.url.path, await request.body())
        if reason:
            note_denied(request, f"agent signature rejected: {reason}")
            raise HTTPException(401, f"Signature rejected: {reason}")

    def agent_current(request: Request, _signature: None = Depends(signature_agent)) -> str:
        """Machine that owns the agent's token, or "*" if it uses the common one."""
        who = white().fleet.identify(extract_token(request), cfg.agent_token)
        if not who:
            note_denied(request, "invalid agent token")
            raise HTTPException(401, "Invalid agent token", headers={"WWW-Authenticate": "Bearer"})
        if cfg.mode == "query":
            note_denied(request, "agent on the query brain", 403)
            raise HTTPException(403, "Agents go to the main brain, not to the query one")
        return who

    def agent_with_own_token(request: Request) -> str:
        who = agent_current(request)
        if who == "*":
            raise HTTPException(403, "To receive tasks the agent needs its own token")
        return who

    def only_control():
        if cfg.mode == "query":
            raise HTTPException(403, "From here you can only look")

    def config_current() -> dict:
        from .panel_settings import TONES, VOICES
        from .ai_choice import MODES as MODES_AI
        from .profiles import level_of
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
        from .panel_settings import ErrorSettings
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

    @app.get("/api/alerts", dependencies=protected)
    def alerts():
        return white().all_of_the_alerts()

    @app.get("/api/alerts/summary", dependencies=protected)
    def alerts_summary():
        listing = white().all_of_the_alerts()
        return {"silence": white().notifier.silence(), "groups": group_up(listing),
                "account": {p: sum(a["priority"] == p for a in listing) for p in PRIORITIES}}

    @app.get("/api/alerts/new_items", dependencies=protected)
    def alerts_new_items():
        """The ones that must pop up now (each one once)."""
        return white().notifier.new_items(white().all_of_the_alerts())

    @app.post("/api/alerts/silence", dependencies=protected + [Depends(only_control)])
    def alerts_silence(s: Silence):
        white().notifier.mute(s.minutes)
        white().log.note("silence_alerts", "user", "panel", {"minutes": s.minutes})
        return white().notifier.silence()

    # ---------- memory ----------

    @app.get("/api/notes/search", dependencies=protected)
    def search_notes(q: str = Query(min_length=2, max_length=200)):
        if not white().vault:
            raise HTTPException(503, "The vault is not connected")
        return white().vault.index.search(q, 8)

    # ---------- electronics workshop ----------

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
        from .camera import WithoutCamera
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
        from .camera import WithoutCamera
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
        from .downloads import DOWNLOADS
        root = Path(os.environ.get("WHITE_DOWNLOADS", "/app/downloads"))
        from .downloads import path_done
        return {"downloads": [{"name": n, "description": d,
                               "has": bool(path_done(root, n)) if n == "usb" else (root / n).is_dir()}
                              for n, d in DOWNLOADS.items()]}

    @app.get("/api/downloads/{name}.zip", dependencies=protected + [Depends(only_control)])
    def download(name: str):
        from fastapi.responses import FileResponse
        from .downloads import pack, path_done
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
        from . import server_voice as vs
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
        from . import server_voice as vs
        return vs.status_voice()

    @app.post("/api/hear", dependencies=protected)
    async def hear(request: Request):
        """Text of an audio (raw body: webm, wav, mp4...) with Whisper. 503 if there is no model."""
        from . import ear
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
        threading.Thread(target=_index_all_models, args=(b, white().vault, True), daemon=True).start()
        return {"ok": True, "message": "Reindexing in the background."}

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

    # The panel goes last so that it does not hide the API routes.
    if dir_panel.is_dir():
        app.mount("/", StaticFiles(directory=dir_panel, html=True), name="panel")

    return app


def app_from_environment() -> FastAPI:
    """uvicorn's entry point (--factory)."""
    mask.install_in_logs()  # no secret goes out in the logs
    return create_app()
