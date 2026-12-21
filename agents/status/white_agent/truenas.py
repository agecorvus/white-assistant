"""TrueNAS apps: check, update, search the catalog and install.

Apps are ALWAYS updated through the TrueNAS middleware (midclt): it takes a snapshot of the app's
volume and allows going back with app.rollback. Updating them by hand with docker would break them.
"""

from __future__ import annotations

import json
import re
import time

from . import shell

CPU_IN_USAGE = 10.0       # % of CPU of an app's containers from which it counts as "in use"
WAIT_UPDATE = 480  # s; less than the 10 min after which the brain gives the task up as expired


def _midclt(*args: str, wait: int = 60):
    ok, text = shell.output(["midclt", "call", *args], wait)
    if not ok:
        return None, text
    try:
        return json.loads(text or "null"), ""
    except ValueError:
        return None, text


def _apps() -> tuple[list[dict] | None, str]:
    return _midclt("app.query", "[]", json.dumps({"select": ["name", "state", "upgrade_available", "version", "human_version"]}))


def _summary_upgrade(app: str) -> str:
    """"2026.11.2_2.0.43 -> 2026.12.0_2.0.44. Changes: ..." (what has changed)."""
    r, _ = _midclt("app.upgrade_summary", app)
    if not isinstance(r, dict):
        return "I don't know to which version"
    changes = re.sub(r"\s+", " ", str(r.get("changelog") or "")).strip()
    text = f"to {r.get('upgrade_human_version') or r.get('latest_human_version')}"
    return text + (f". Changes: {changes[:400]}" if changes else ". The catalog has no release notes")


def _cpu_app(app: str) -> float:
    """CPU the app's containers (ix-<app>-...) use right now."""
    ok, text = shell.output(["docker", "stats", "--no-stream", "--format", "{{.Name}}\t{{.CPUPerc}}"], 30)
    total = 0.0
    for line in text.splitlines() if ok else []:
        name, _, cpu = line.partition("\t")
        if name.startswith(f"ix-{app}-"):
            try:
                total += float(cpu.strip().rstrip("%"))
            except ValueError:
                pass
    return round(total, 1)


def check_updates() -> tuple[bool, str]:
    apps, error = _apps()
    if apps is None:
        return False, "I can only check the apps of a TrueNAS (with midclt). " + error[:200]
    pending_items = [a for a in apps if a.get("upgrade_available")]
    if not pending_items:
        return True, f"All {len(apps)} apps are up to date."
    lines = [f"{a['name']} ({a.get('state', '?').lower()}): from {a.get('human_version', '?')} "
              f"{_summary_upgrade(a['name'])}" for a in pending_items]
    return True, f"{len(pending_items)} of {len(apps)} apps have a new version:\n" + "\n".join(lines)


def update_app(app: str, trial: bool) -> tuple[bool, str]:
    apps, error = _apps()
    if apps is None:
        return False, "I can only update the apps of a TrueNAS (with midclt). " + error[:200]
    data = next((a for a in apps if a.get("name") == app), None)
    if not data:
        return False, f"There is no app {app}. There are: {', '.join(a['name'] for a in apps)}"
    if not data.get("upgrade_available"):
        return False, f"{app} is already up to date ({data.get('human_version')})"
    before = data.get("human_version", "?")
    cpu = _cpu_app(app)
    in_usage = cpu >= CPU_IN_USAGE
    if trial:
        usage = f"Right now it IS IN USE (CPU {cpu}%): I would wait until it is not" if in_usage else f"Right now it is not in use (CPU {cpu}%)"
        return True, (f"I would do: update {app} from {before} {_summary_upgrade(app)}. "
                      f"First, TrueNAS takes a snapshot of the app and its paths. {usage}. "
                      f"To go back: midclt call app.rollback {app} '{{\"app_version\": \"{data.get('version', '?')}\"}}'")
    if in_usage:
        return False, f"I won't update {app}: it is in use (CPU {cpu}%). Ask me again when it is not."
    changes = _summary_upgrade(app)  # read before: afterwards there is no "upgrade" any more
    ok, text = shell.output(["midclt", "call", "-j", "app.upgrade", app,
                         json.dumps({"app_version": "latest", "snapshot_hostpaths": True})], WAIT_UPDATE)
    afterwards, _ = _apps()
    new = next((a for a in afterwards or [] if a.get("name") == app), {})
    if not ok:
        return False, f"Updating {app} failed: {text[-600:]}"
    return True, (f"{app} updated: from {before} to {new.get('human_version', '?')}; "
                  f"state {str(new.get('state', '?')).lower()}. Requested: {changes}. "
                  f"To go back: app.rollback to version {data.get('version', '?')}.")


def catalog_apps(looks_up: str) -> tuple[bool, str]:
    available, error = _midclt("app.available", "[]", json.dumps({"limit": 2000}), wait=120)
    if available is None:
        return False, "I can only look at the catalog of a TrueNAS (with midclt). " + error[:200]
    b = looks_up.lower()
    found = [a for a in available if b in str(a.get("name", "")).lower() or b in str(a.get("title", "")).lower()]
    if not found:
        return True, f'Nothing in the catalog matches "{looks_up}".'
    installed = {a.get("name") for a in (_apps()[0] or [])}
    lines = [f"{a.get('name')} ({a.get('train', '?')}, {a.get('latest_app_version') or a.get('latest_version', '?')})"
              + (" · already installed" if a.get("name") in installed else "") for a in found[:10]]
    return True, f"{len(found)} in the catalog:\n" + "\n".join(lines)


def _pool_apps() -> str | None:
    cfg, _ = _midclt("docker.config")
    return cfg.get("pool") if isinstance(cfg, dict) and cfg.get("pool") else None


def install_app(app: str, trial: bool) -> tuple[bool, str]:
    available, error = _midclt("app.available", json.dumps([["name", "=", app]]), wait=120)
    if available is None:
        return False, "I can only install apps on a TrueNAS (with midclt). " + error[:200]
    if not available:
        return False, f'There is no app "{app}" in the catalog. Search first with catalog_apps.'
    sheet = available[0]
    train = sheet.get("train") or "stable"
    if app in {a.get("name") for a in (_apps()[0] or [])}:
        return False, f"{app} is already installed."
    pool = _pool_apps()
    if not pool:
        return False, "I don't know which pool the apps are on (docker.config has no pool)."
    name_snap = f"white-before-install-{app}-{time.strftime('%Y%m%d-%H%M%S')}"
    if trial:
        return True, (f"I would do: snapshot {pool}/ix-apps@{name_snap} and then install {app} ({train}, "
                      f"{sheet.get('latest_app_version') or sheet.get('latest_version', '?')}) with its default values. "
                      f"If the app asks for required data (paths, passwords), I stop and tell you which. "
                      f"To undo it: midclt call -j app.delete {app}.")
    _, error = _midclt("zfs.snapshot.create", json.dumps({"dataset": f"{pool}/ix-apps", "name": name_snap,
                                                           "recursive": True}))
    if error:
        return False, f"I'm doing nothing: I couldn't take the snapshot first ({error[:200]})."
    ok, text = shell.output(["midclt", "call", "-j", "app.create",
                         json.dumps({"app_name": app, "catalog_app": app, "train": train, "values": {}})], WAIT_UPDATE)
    if not ok:
        return False, (f"{app} was not installed (snapshot {name_snap} taken, nothing changed): {text[-500:]}. "
                       "It probably needs required data: install it from the TrueNAS web page.")
    return True, f"{app} installed. Snapshot taken first: {pool}/ix-apps@{name_snap}. To remove it: app.delete {app}."
