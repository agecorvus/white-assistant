"""Welcome guide.

"The first time it starts, a short guide that checks what is connected and what
is missing, and tells me the next step."

`check(white)` goes through the pieces in order of importance and returns each one
with its status: `ok` (connected), `missing` (needed for the basics) or `later`
(optional: it does not block anything). The "next step" is the first one missing.
The panel shows it the first time (and on request); in the chat, "what am I
missing?" or "welcome" (no AI, 0 tokens).
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from . import watchdog

KEY_VIEW = "welcome_view"


def _step(name: str, status: str, detail: str, following: str = "") -> dict:
    return {"name": name, "status": status, "detail": detail, "following": following}


def check(j) -> list[dict]:
    cfg = j.cfg
    steps = [_step("Panel and token", "ok", "You're in: the token works.")]

    if cfg.provider_active("claude"):
        steps.append(_step("AI (Claude)", "ok", f"Key set; AI in {cfg.ai_mode} mode (Haiku for simple things, Sonnet for hard ones, Opus if you ask for it)."))
    else:
        steps.append(_step("AI (Claude)", "missing", "No key: I only understand simple commands.",
                           "On the server: sudo bash scripts/setup/put_key.sh and restart White."))

    if j.vault:
        steps.append(_step("Memory (Obsidian)", "ok", f"Vault connected; I only write in {cfg.folder_vault}."))
    else:
        steps.append(_step("Memory (Obsidian)", "missing", "I can't see the vault: I'm not saving notes or projects.",
                           "Set WHITE_VAULT in .env and the vault volume in docker-compose.yml."))

    reports = j.agents.all_of() if j.agents else {}
    up_to_date = sorted(e for e, d in reports.items() if d["up_to_date"])
    silent = sorted(e for e, d in reports.items() if not d["up_to_date"])
    if up_to_date and not silent:
        steps.append(_step("Machine agents", "ok", f"Reporting: {', '.join(up_to_date)}."))
    elif up_to_date:
        steps.append(_step("Machine agents", "missing", f"Reporting: {', '.join(up_to_date)}; silent: {', '.join(silent)}.",
                           f"Check that {silent[0]} is on and its agent is running (docs/agents.md)."))
    else:
        steps.append(_step("Machine agents", "missing", "No machine sends me reports.",
                           "Install the status agent on the server and your other machines (docs/agents.md)."))

    log = j.fleet.log() if j.fleet else {}
    with_token = sorted(e for e, d in log.items() if d["token_own"])
    if with_token:
        steps.append(_step("Commands to the machines", "ok", f"I can send tasks to: {', '.join(with_token)}."))
    elif log:
        steps.append(_step("Commands to the machines", "missing", "No agent has its own token: I can't send them tasks.",
                           "In the panel, Network and agents: generate its token and put it in its agent.env."))

    disp = getattr(j.agents, "devices", None) if j.agents else None
    if disp is not None:
        if disp.listing():
            steps.append(_step("Network map", "ok", f"I can see {len(disp.listing())} devices through ARP."))
        else:
            steps.append(_step("Network map", "later", "I can't see any devices yet.",
                               "Set ARP=1 in one machine's agent.env (docs/agents.md)."))

    now = datetime.now(ZoneInfo(cfg.zone_hourly))
    path = cfg.dir_data / "watchdog.json"
    if watchdog.read(path):
        old = [a for a in watchdog.alerts(path, now) if "has not checked" in a["message"]]
        steps.append(_step("Watchdog", "missing" if old else "ok",
                           old[0]["message"] if old else "It watches me from the outside every few minutes.",
                           "Check its cron task on the server." if old else ""))
    else:
        steps.append(_step("Watchdog", "missing", "Nobody watches White from the outside.",
                           "Install its cron task (command in docs/robustness.md, section Watchdog)."))

    strongbox = getattr(j, "strongbox", None)
    if strongbox and strongbox.configured:
        try:
            n = len(strongbox.listing())
            steps.append(_step("Strongbox", "ok", f"Encrypted; {n} credential(s) stored."))
        except Exception as exc:  # noqa: BLE001 - the guide does not fall over because of the strongbox
            steps.append(_step("Strongbox", "missing", str(exc), "Check STRONGBOX_KEY in .env (docs/security.md)."))
    else:
        steps.append(_step("Strongbox", "later", "No key: I don't store credentials (router, PC...).",
                           "On the server: sudo bash scripts/setup/strongbox.sh init and restart White."))

    steps.append(_step("Turn on the PC (Wake-on-LAN)", "later", "Needs an always-on machine on the same network with an agent.",
                       "Install the agent on that machine."))
    steps.append(_step("Voice", "later", "Needs a USB speaker with a microphone.", "Connect the USB speaker."))
    steps.append(_step("Telegram", "later", "Optional: talk to White from your phone.", "Create a bot with @BotFather and set TELEGRAM_TOKEN."))
    return steps


def following(steps: list[dict]) -> dict | None:
    for status in ("missing", "later"):
        for p in steps:
            if p["status"] == status:
                return p
    return None


def text(steps: list[dict]) -> str:
    marks = {"ok": "✓", "missing": "✗", "later": "·"}
    lines = [f"{marks[p['status']]} {p['name']}: {p['detail']}" for p in steps]
    s = following(steps)
    if s:
        lines.append(f"Next step: {s['following'] or s['detail']}")
    else:
        lines.append("Everything connected.")
    return "\n".join(lines)


def view(db) -> bool:
    with db.cursor() as cur:
        f = cur.execute("SELECT value FROM settings WHERE key = ?", (KEY_VIEW,)).fetchone()
    return bool(f and f["value"])


def mark_view(db, ts: str) -> None:
    with db.cursor() as cur:
        cur.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (KEY_VIEW, ts))
