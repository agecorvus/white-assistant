"""White's configuration.

Everything is read from environment variables (see .env.example at the root of
the repo). No keys in the code: if something mandatory is missing, the program
refuses to start with a clear message.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# AI providers known to the spending counter.
PROVIDERS = ("claude", "gemini", "gpt")

# Default prices in dollars per million tokens (input, output). Source: Anthropic price table
# (November 2026). Override with PRICES_EXTRA without touching the code.
PRICES_BY_DEFAULT: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    # Gemini (paid price; Google's free tier costs nothing, but it is counted the same to avoid
    # underestimating). Source: public price tables, December 2026.
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-flash-lite-latest": (0.30, 2.50),  # alias: always the newest Flash-Lite
    # Flash 3.8: 0.75 / 3.75 until the end of 2026 and double from January 2027. The 2027 price is
    # already used so the limits don't fall short.
    "gemini-3.8-flash": (1.50, 7.50),
    "gemini-flash-latest": (1.50, 7.50),  # alias: always the newest Flash
}
GEMINI_BY_DEFAULT = "gemini-flash-lite-latest"
# For hard questions that have nothing to do with the home (instead of Sonnet).
GEMINI_GOOD_BY_DEFAULT = "gemini-flash-latest"


class ErrorConfig(RuntimeError):
    """Incomplete or unsafe configuration."""


def _float(name: str, default: float) -> float:
    value = os.environ.get(name, "").strip()
    if not value:
        return default
    try:
        return float(value.replace(",", "."))
    except ValueError as exc:
        raise ErrorConfig(f'{name} must be a number (got "{value}")') from exc


def _int(name: str, default: int) -> int:
    return int(_float(name, default))


def _option(name: str, default: str, valid_ones: tuple[str, ...]) -> str:
    value = os.environ.get(name, default).strip().lower() or default
    if value not in valid_ones:
        raise ErrorConfig(f"{name} must be one of {', '.join(valid_ones)} (got \"{value}\")")
    return value


def _tone() -> str:
    return _option("WHITE_TONE", "white", ("serious", "humor", "white"))


# Example machines to watch: name=ip:port,port;... A machine counts as on if it answers on any of
# its TCP ports.
MACHINES_BY_DEFAULT = (
    "TrueNAS=192.168.1.10:443,22;pihole=192.168.1.11:22;"
    "minipc=192.168.1.12:22;PC=192.168.1.20:445,3389,22,135"
)


def _machines() -> dict[str, tuple[str, tuple[int, ...]]]:
    text = os.environ.get("MACHINES", "").strip() or MACHINES_BY_DEFAULT
    machines = {}
    for chunk in filter(None, (t.strip() for t in text.split(";"))):
        try:
            name, target = chunk.split("=")
            ip, ports = target.split(":")
            machines[name.strip()] = (ip.strip(), tuple(int(x) for x in ports.split(",")))
        except ValueError as exc:
            raise ErrorConfig(f'MACHINES is malformed at "{chunk}". Format: name=ip:port,port') from exc
    return machines


def _prices() -> dict[str, tuple[float, float]]:
    """PRICES_EXTRA accepts "model=input/output;model2=input/output"."""
    prices = dict(PRICES_BY_DEFAULT)
    extra = os.environ.get("PRICES_EXTRA", "").strip()
    for chunk in filter(None, (t.strip() for t in extra.split(";"))):
        try:
            model, values = chunk.split("=")
            input, output = values.split("/")
            prices[model.strip()] = (float(input), float(output))
        except ValueError as exc:
            raise ErrorConfig(
                f'PRICES_EXTRA is malformed at "{chunk}". Format: model=input/output'
            ) from exc
    return prices


# Low starting limits (daily, monthly) in dollars, to avoid surprises.
BY_DEFAULT_LIMITS = {"claude": (1.0, 15.0), "gemini": (0.5, 8.0), "gpt": (0.5, 8.0)}


@dataclass(frozen=True)
class Limits:
    """Spending limits of one provider, in dollars."""

    daily: float
    monthly: float


@dataclass(frozen=True)
class Config:
    token: str
    dir_data: Path
    zone_hourly: str
    # Personality: how it addresses the user and its tone.
    treatment: str
    tone: str  # white | serious | humor
    # Models and keys (empty = provider disabled).
    claude_model: str
    claude_key: str
    gemini_model: str
    gemini_key: str
    gpt_model: str
    gpt_key: str
    claude_effort: str      # low | medium | high
    claude_fallback: bool     # retry on another model if the main one refuses
    # Machines and panel.
    machines: dict[str, tuple[str, tuple[int, ...]]]  # name -> (ip, ports)
    pc_mac: str
    url_panel: str
    mode: str                 # full | query (look only, for the tunnel)
    minutes_pending: int
    # Spending control.
    limit_tokens_request: int
    alert_percent: float
    # Separate token for the status agents (empty = reports are not accepted).
    agent_token: str = ""
    # If true, every agent request must be signed (X-Mark / X-Signature). If not, it only warns.
    signature_mandatory: bool = False
    # Obsidian vault. Empty = memory disabled.
    dir_vault: Path | None = None
    folder_vault: str = "80-White"
    # Quiet hours for alerts ("23:00-08:00"; empty = no quiet hours).
    silence: str = ""
    # Home network for the devices (agents' ARP): "192.168.1.0/24".
    network_lan: str = "192.168.1.0/24"
    # The first time a machine tool is confirmed, it is simulated.
    trial_first_time: bool = True
    # Family profiles (profiles.py): {token: name}. Empty = administrator only.
    family: dict[str, str] = field(default_factory=dict)
    # Name of the assistant (can be changed in the panel).
    name: str = "White"
    # Which AI answers by default (ai_choice.py): auto | quick | medium | powerful.
    ai_mode: str = "auto"
    # Library of workshop 3D models (library3d.py). None = no library.
    dir_models3d: Path | None = None
    gemini_model_good: str = GEMINI_GOOD_BY_DEFAULT  # Gemini for hard questions without tools
    # Strongbox key (strongbox.py): 32 bytes in base64. Empty = box disabled.
    strongbox_key: str = ""
    log_days: int = 90  # retention of the action log
    report_hour: str = "08:00"  # time of the daily report
    limits: dict[str, Limits] = field(default_factory=dict)
    prices: dict[str, tuple[float, float]] = field(default_factory=dict)

    def provider_active(self, provider: str) -> bool:
        return bool(getattr(self, f"{provider}_key", ""))


def _agent_token(token_panel: str) -> str:
    value = os.environ.get("AGENT_TOKEN", "").strip()
    if value and len(value) < 32:
        raise ErrorConfig("AGENT_TOKEN is too short (minimum 32 characters)")
    if value and value == token_panel:
        raise ErrorConfig("AGENT_TOKEN must be different from WHITE_TOKEN")
    return value


def _network_lan() -> str:
    from .devices import read_networks
    value = os.environ.get("NETWORK_LAN", "192.168.1.0/24").strip()
    try:
        read_networks(value)
    except ValueError as exc:
        raise ErrorConfig(f'NETWORK_LAN is malformed ("{value}"). Format: 192.168.1.0/24') from exc
    return value


def _family(token_panel: str) -> dict[str, str]:
    from .profiles import ErrorProfiles, read_family
    busy = {token_panel, os.environ.get("AGENT_TOKEN", "").strip()} - {""}
    try:
        return read_family(os.environ.get("FAMILY", ""), busy)
    except ErrorProfiles as exc:
        raise ErrorConfig(str(exc)) from exc


def _silence() -> str:
    from .alerts import ErrorSilence, read_band
    value = os.environ.get("SILENCE", "23:00-08:00").strip()
    try:
        read_band(value)
    except ErrorSilence as exc:
        raise ErrorConfig(str(exc)) from exc
    return value


def load() -> Config:
    token = os.environ.get("WHITE_TOKEN", "").strip()
    if len(token) < 32:
        raise ErrorConfig(
            "WHITE_TOKEN is missing or too short (minimum 32 characters). "
            "Generate one with: python3 scripts/setup/generate_token.py"
        )

    limits = {
        p: Limits(
            daily=_float(f"LIMIT_DAILY_USD_{p.upper()}", BY_DEFAULT_LIMITS[p][0]),
            monthly=_float(f"LIMIT_MONTHLY_USD_{p.upper()}", BY_DEFAULT_LIMITS[p][1]),
        )
        for p in PROVIDERS
    }

    return Config(
        token=token,
        dir_data=Path(os.environ.get("WHITE_DATA", "/data")),
        zone_hourly=os.environ.get("TZ", "Europe/Madrid"),
        treatment=os.environ.get("WHITE_TREATMENT", "Boss").strip(),
        tone=_tone(),
        claude_model=os.environ.get("CLAUDE_MODEL", "claude-opus-5-5"),
        claude_key=os.environ.get("ANTHROPIC_API_KEY", "").strip(),
        gemini_model=os.environ.get("GEMINI_MODEL", "").strip() or GEMINI_BY_DEFAULT,
        gemini_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        gemini_model_good=os.environ.get("GEMINI_MODEL_GOOD", "").strip() or GEMINI_GOOD_BY_DEFAULT,
        gpt_model=os.environ.get("GPT_MODEL", ""),
        gpt_key=os.environ.get("OPENAI_API_KEY", "").strip(),
        claude_effort=_option("CLAUDE_EFFORT", "low", ("low", "medium", "high")),
        claude_fallback=os.environ.get("CLAUDE_FALLBACK", "1").strip() != "0",
        machines=_machines(),
        pc_mac=os.environ.get("PC_MAC", "").strip().lower(),
        url_panel=os.environ.get("WHITE_URL_PANEL", "http://192.168.1.10:8700").strip(),
        mode=_option("WHITE_MODE", "full", ("full", "query")),
        minutes_pending=_int("MINUTES_PENDING", 10),
        log_days=_int("LOG_DAYS", 90),
        limit_tokens_request=_int("LIMIT_TOKENS_REQUEST", 4000),
        alert_percent=_float("ALERT_PERCENT", 80.0),
        agent_token=_agent_token(token),
        signature_mandatory=os.environ.get("AGENT_SIGNATURE_MANDATORY", "").strip().lower() in ("1", "true", "yes"),
        dir_vault=Path(os.environ["WHITE_VAULT"]) if os.environ.get("WHITE_VAULT", "").strip() else None,
        folder_vault=os.environ.get("WHITE_FOLDER_VAULT", "80-White").strip() or "80-White",
        limits=limits,
        prices=_prices(),
        silence=_silence(),
        network_lan=_network_lan(),
        trial_first_time=_option("TRIAL_FIRST_TIME", "yes", ("yes", "no")) == "yes",
        family=_family(token),
        name=os.environ.get("WHITE_NAME", "White").strip()[:20] or "White",
        dir_models3d=Path(os.environ["WHITE_MODELS3D"]) if os.environ.get("WHITE_MODELS3D", "").strip() else None,
        ai_mode=_option("AI_MODE", "auto", ("auto", "gemini", "quick", "medium", "powerful")),
        strongbox_key=os.environ.get("STRONGBOX_KEY", "").strip(),
        report_hour=os.environ.get("REPORT_HOUR", "08:00").strip() or "08:00",
    )
