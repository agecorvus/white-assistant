"""Configuration from the panel.

Name, tone, voice, colour and style of the orb, spending limits, quiet hours and
permissions of each tool, without having to edit files.

- `.env` gives the start-up values; what is changed in the panel is stored in the
  `settings` table (key `config_panel`, JSON) and **wins over .env**. To go back to
  the .env values, "Reset" in the panel (deletes those changes).
- It is applied live, without restarting. The read-only service (8701) shares the
  database and picks it up on its next message (`refresh`).
- Secrets (tokens, API keys) are NOT changed from here: they stay in `.env`, with
  `scripts/setup/put_key.sh`.
- **Tool permissions can only be tightened.** Disable a tool, demand confirmation
  or leave it to the administrator only. The built-in confirmation of the tools
  that have it cannot be removed (turning on, turning off, deleting...).
"""

from __future__ import annotations

import json
import re

from .alerts import ErrorSilence, read_band
from .config import PROVIDERS, Limits
from .db import BaseData
from .ai_choice import MODES as MODES_AI

KEY = "config_panel"
TONES = ("white", "serious", "humor")
# Piper voices on offer. For now only the choice is stored.
VOICES = ("en_US-lessac-medium", "en_US-ryan-medium", "en_GB-alba-medium", "es_MX-ald-medium")
MAX_LIMIT_USD = 1000.0
_COLOR = re.compile(r"^(#[0-9a-fA-F]{6}|[a-z0-9_-]{1,20})$")
_STYLE = re.compile(r"^[a-z0-9_-]{1,20}$")


class ErrorSettings(ValueError):
    pass


def _text(value, name: str, maximum: int = 30) -> str:
    v = str(value or "").strip()
    if not v or len(v) > maximum or any(c in v for c in "\n\r<>{}"):
        raise ErrorSettings(f"{name}: from 1 to {maximum} characters, without line breaks or < > {{ }}")
    return v


def validate(changes: dict, tools: dict) -> dict:
    """Checks a partial change and returns it clean. Raises ErrorSettings if something is not valid."""
    if not isinstance(changes, dict):
        raise ErrorSettings("Invalid format")
    clean: dict = {}
    for key, value in changes.items():
        if key == "name":
            clean["name"] = _text(value, "Assistant name", 20)
        elif key == "treatment":
            clean["treatment"] = _text(value, "Treatment", 30)
        elif key == "tone":
            if value not in TONES:
                raise ErrorSettings(f"Tone: {' or '.join(TONES)}")
            clean["tone"] = value
        elif key == "ai":
            if value not in MODES_AI:
                raise ErrorSettings("AI: auto, quick, medium or powerful")
            clean["ai"] = value
        elif key == "voice":
            if value not in VOICES:
                raise ErrorSettings("Unknown voice")
            clean["voice"] = value
        elif key == "sphere":
            if not isinstance(value, dict):
                raise ErrorSettings("Orb: {color, style}")
            sphere = {}
            if "color" in value:
                if not _COLOR.match(str(value["color"])):
                    raise ErrorSettings("Colour: a name or #rrggbb")
                sphere["color"] = str(value["color"])
            if "style" in value:
                if not _STYLE.match(str(value["style"])):
                    raise ErrorSettings("Invalid style")
                sphere["style"] = str(value["style"])
            clean["sphere"] = sphere
        elif key == "silence":
            try:
                read_band(str(value or ""))
            except ErrorSilence as exc:
                raise ErrorSettings(str(exc)) from exc
            clean["silence"] = str(value or "").strip()
        elif key == "limits":
            if not isinstance(value, dict):
                raise ErrorSettings("Limits: {provider: {daily, monthly}}")
            limits = {}
            for prov, lim in value.items():
                if prov not in PROVIDERS or not isinstance(lim, dict):
                    raise ErrorSettings(f"Unknown provider: {prov}")
                try:
                    daily, monthly = float(lim["daily"]), float(lim["monthly"])
                except (KeyError, TypeError, ValueError) as exc:
                    raise ErrorSettings(f"{prov}: daily and monthly amounts in dollars are missing") from exc
                if not (0 <= daily <= MAX_LIMIT_USD and 0 <= monthly <= MAX_LIMIT_USD):
                    raise ErrorSettings(f"{prov}: limits between 0 and ${MAX_LIMIT_USD:.0f}")
                if daily > monthly:
                    raise ErrorSettings(f"{prov}: the daily limit cannot exceed the monthly one")
                limits[prov] = {"daily": round(daily, 2), "monthly": round(monthly, 2)}
            clean["limits"] = limits
        elif key == "permissions":
            if not isinstance(value, dict):
                raise ErrorSettings("Permissions: {tool: {active, confirm, only_admin}}")
            permissions = {}
            for name, p in value.items():
                if name not in tools or not isinstance(p, dict):
                    raise ErrorSettings(f"Unknown tool: {name}")
                h = tools[name]
                q = {k: bool(p[k]) for k in ("enabled", "confirm", "only_admin") if k in p}
                if h.confirm and q.get("confirm") is False:
                    raise ErrorSettings(f'"{name}" has mandatory confirmation: it cannot be removed')
                permissions[name] = q
            clean["permissions"] = permissions
        else:
            raise ErrorSettings(f"Unknown setting: {key}")
    return clean


class SettingsPanel:
    def __init__(self, db: BaseData):
        self.db = db
        self._raw: str | None = None   # last JSON applied (to refresh only if it changes)

    def read(self) -> dict:
        with self.db.cursor() as cur:
            f = cur.execute("SELECT value FROM settings WHERE key = ?", (KEY,)).fetchone()
        try:
            return json.loads(f["value"]) if f and f["value"] else {}
        except ValueError:
            return {}

    def _write(self, data: dict) -> None:
        with self.db.cursor() as cur:
            cur.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (KEY, json.dumps(data, ensure_ascii=False) if data else ""))

    def save(self, changes: dict, tools: dict) -> dict:
        """Merges a validated change with what is stored. Returns everything stored."""
        clean = validate(changes, tools)
        data = self.read()
        for key, value in clean.items():
            if key in ("limits", "permissions", "sphere"):
                base = dict(data.get(key, {}))
                for k, v in value.items():
                    base[k] = {**base.get(k, {}), **v} if isinstance(v, dict) else v
                data[key] = base
            else:
                data[key] = value
        self._write(data)
        return data

    def reset(self) -> None:
        self._write({})

    def changed(self) -> str | None:
        """Returns the stored JSON if it has changed since it was last applied."""
        with self.db.cursor() as cur:
            f = cur.execute("SELECT value FROM settings WHERE key = ?", (KEY,)).fetchone()
        raw = f["value"] if f else ""
        if raw == self._raw:
            return None
        self._raw = raw
        return raw


def apply(cfg, base: dict, data: dict, notifier=None) -> None:
    """Applies the stored settings to the configuration in use.

    `cfg` is immutable on purpose (frozen) so nothing changes it by accident; this is
    the only place that does, with object.__setattr__. That way the core, the spending
    control and the orchestrator, which share the object, all see it at once.
    `base` holds the .env values, to go back to them on reset.
    """
    def put(field, value):
        object.__setattr__(cfg, field, value)

    put("name", data.get("name", base["name"]))
    put("treatment", data.get("treatment", base["treatment"]))
    put("tone", data.get("tone", base["tone"]))
    put("silence", data.get("silence", base["silence"]))
    put("ai_mode", data.get("ai", base.get("ai_mode", "auto")))
    for prov in PROVIDERS:
        lim = (data.get("limits") or {}).get(prov)
        cfg.limits[prov] = Limits(daily=lim["daily"], monthly=lim["monthly"]) if lim else base["limits"][prov]
    if notifier is not None:
        notifier.band = read_band(cfg.silence)


def base_of(cfg) -> dict:
    """The .env values the panel can override (stored at start-up)."""
    return {"name": cfg.name, "treatment": cfg.treatment, "tone": cfg.tone,
            "silence": cfg.silence, "limits": dict(cfg.limits), "ai_mode": cfg.ai_mode}
