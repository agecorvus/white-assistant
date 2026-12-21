"""Does the tasks the brain asks for, or rehearses them when they arrive as a trial."""

from __future__ import annotations

import subprocess

from . import shell, truenas
from .actions import HOST, MAC, NAME, PACKAGE, PARAMS, POWER, SYSTEMS, permitted
from .config import listing
from .measures import _status_by_cgroup, measure_containers, measure_disks, measure_pools
from .packages import packages
from .power import power, wol
from .web import open_web


def _exists_service(name: str) -> bool:
    ok, text = shell.output(["systemctl", "show", "-p", "LoadState", "--value", name], 10)
    if ok:
        return text.strip() not in ("", "not-found")
    return _status_by_cgroup(name) != "unknown"   # systemctl can't connect: look at the unit on disk


def _reason_service(name: str) -> str:
    """Why a service is not found: what systemctl answers (to diagnose the sandbox)."""
    ok, text = shell.output(["systemctl", "show", "-p", "LoadState", "--value", name], 10)
    return f" (systemctl: {'ok' if ok else 'failed'}: {text[:160] or 'no output'})"


def _status_container(name: str) -> str | None:
    ok, text = shell.output(["docker", "inspect", "-f", "{{.State.Status}}", name], 15)
    return text.strip() if ok else None


def do_task(cfg: dict, task: dict) -> tuple[bool, str]:
    """Does (or rehearses) a task of the allowlist. Returns (ok, output)."""
    action = task.get("action", "")
    params = task.get("params") if isinstance(task.get("params"), dict) else {}
    trial = bool(task.get("trial"))
    if action not in permitted(cfg):
        return False, f"This machine does not allow \"{action}\" (ACTIONS={','.join(permitted(cfg))})"
    key = PARAMS.get(action)
    value = str(params.get(key, "")) if key else ""
    if key == "package" and not PACKAGE.match(value):
        return False, "Invalid package name"
    if key in ("service", "container", "app") and not NAME.match(value):
        return False, f"Invalid {key} name"
    if key == "host" and not HOST.match(value):
        return False, "Invalid host"
    if key == "command" and (not value or len(value) > 500 or "\n" in value):
        return False, "Invalid command"
    if key == "system" and value not in SYSTEMS:
        return False, f"Invalid system (it can be: {', '.join(SYSTEMS)})"
    if key == "mac":
        value = value.lower().replace("-", ":")
        if not MAC.match(value):
            return False, "Invalid MAC"
    if action == "turn_on_machine":
        return wol(value, trial)
    if action in POWER:
        return power(cfg, action, value, trial)
    if action in ("open_url", "open_workshop", "open_chrome"):
        return open_web(cfg, action, value.strip(), trial)
    if action == "open_app":
        # APPS=name=path;name=path (same as on Windows): only the ones on the list are opened
        mapping = dict(p.split("=", 1) for p in cfg.get("APPS", "").replace("\n", ";").split(";") if "=" in p)
        mapping = {k.strip().lower(): v.strip() for k, v in mapping.items()}
        path = mapping.get(value.lower())
        if not path:
            return False, f"\"{value}\" is not in this machine's APPS list ({', '.join(mapping) or 'empty'})"
        if trial:
            return True, f"I would do: open {path}"
        try:
            subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        except OSError as exc:
            return False, str(exc)
        return True, f"Opened {value}"

    if action == "service_status":
        if not _exists_service(value):
            return False, f"There is no service {value}" + _reason_service(value)
        ok, text = shell.output(["systemctl", "is-active", value], 10)
        if not text or "Failed" in text:
            text = _status_by_cgroup(value)
        return True, f"{value}: {text}"
    if action == "service_log":
        return shell.output(["journalctl", "-u", value, "-n", "30", "--no-pager", "-o", "short"])
    if action == "disk_space":
        portions = [f"{d['point']}: {d['free_gb']} GB free of {d['total_gb']} ({d['usage_pct']}%)"
                    if "total_gb" in d else f"{d['point']}: {d['error']}" for d in measure_disks(listing(cfg.get("DISKS", "/")))]
        if cfg.get("ZFS") == "1":
            portions += [f"pool {p['name']}: {p['health']}, {p['usage_pct']}%" for p in measure_pools()]
        return True, "; ".join(portions)
    if action == "containers":
        return True, "; ".join(f"{c['name']}: {c['status']}" for c in measure_containers()) or "none"
    if action == "ping":
        return shell.output(["ping", "-c", "3", "-W", "2", value], 15)
    if action == "check_updates":
        return truenas.check_updates()
    if action == "update_app":
        return truenas.update_app(value, trial)
    if action in ("search_package", "install_package", "uninstall_package"):
        return packages(action, value, trial)
    if action == "catalog_apps":
        return truenas.catalog_apps(value)
    if action == "install_app":
        return truenas.install_app(value, trial)

    if action == "restart_service":
        if not _exists_service(value):
            return False, f"There is no service {value}"
        if trial:
            _, now = shell.output(["systemctl", "is-active", value], 10)
            return True, f'I would do: systemctl restart {value}. Right now it is "{now}"'
        ok, text = shell.output(["systemctl", "restart", value], 60)
        _, now = shell.output(["systemctl", "is-active", value], 10)
        return ok, f'Restarted; now "{now}". {text}'.strip()
    if action == "restart_container":
        status = _status_container(value)
        if status is None:
            return False, f"There is no container {value} (or I can't query Docker)"
        if trial:
            return True, f'I would do: docker restart {value}. Right now it is "{status}"'
        ok, text = shell.output(["docker", "restart", value], 90)
        return ok, f"Restarted; now \"{_status_container(value)}\". {text if not ok else ''}".strip()
    if action == "terminal":
        if trial:
            return True, f"I would do in the terminal: {value}"
        # Free command: authorised twice (TERMINAL=1 here and in the panel) and confirmed.
        try:
            r = subprocess.run(["/bin/sh", "-c", value], capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return False, "The command took more than 60 s"
        return r.returncode == 0, ((r.stdout + r.stderr).strip() or f"code {r.returncode}")[-shell.MAX_OUTPUT:]
    return False, f"Unknown action: {action}"
