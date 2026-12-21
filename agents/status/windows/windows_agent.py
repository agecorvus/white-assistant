"""White agent for Windows: it reports and, if you authorise it, does tasks.

Python 3 standard library only. Every INTERVAL seconds it sends the brain CPU, RAM, disks and
uptime. It installs nothing and changes nothing on the machine by itself.

It is a single file on purpose: the brain serves it whole and the agent replaces itself with the
new version after checking its SHA-256 (see update()).

Configuration (KEY=value file, see agent.env.example in this folder):
  WHITE_URL, AGENT_TOKEN, MACHINE, DISKS=C:\\, INTERVAL=120
  TASKS=1 (does tasks), ACTIONS=list, APPS=name=path;...,
  DOMAINS=domain,domain (pages open_url/open_chrome may open; empty = none),
  WORKSHOP_URL=(optional, WHITE_URL by default), CHROME=path of chrome.exe (optional),
  TERMINAL=1 (PowerShell; it must be authorised in the panel too), SELF_UPDATE=0 (never update)
Try it without sending anything:  python windows_agent.py --config agent.env --show
"""
from __future__ import annotations

import argparse
import hashlib
import ctypes
import json
import os
import re
import shutil
import subprocess
import socket
import sys
from pathlib import Path
import time
import urllib.error
import urllib.request

VERSION = "4-windows"

# Same closed list as the brain (brain/white/fleet.py). Whatever is not here and in ACTIONS= of the
# configuration file is not done.
READING = ("disk_space", "ping")
CHANGE = ("turn_off_machine", "restart_machine", "suspend_machine", "lock_machine", "open_app", "open_url", "open_workshop", "open_chrome",
          "change_system",
          "install_package", "uninstall_package")
ALL_OF = READING + CHANGE + ("terminal",)
HOST = re.compile(r"^[A-Za-z0-9.-]{1,80}$")
NAME = re.compile(r"^[A-Za-z0-9@._:-]{1,80}$")
MAX_OUTPUT = 4000
PACKAGE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._+-]{0,60}$")   # never starts with "-"
WAIT_POWER = 10   # s between answering the brain and turning off/restarting


def read_config(path: str) -> dict:
    cfg = {}
    with open(path, encoding="utf-8-sig") as f:   # Notepad adds a BOM
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                cfg[key.strip()] = value.strip().strip('"').strip("'")
    return cfg


class _Memory(ctypes.Structure):
    _fields_ = [("length", ctypes.c_ulong), ("loading", ctypes.c_ulong),
                ("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong),
                ("total_pag", ctypes.c_ulonglong), ("free_pag", ctypes.c_ulonglong),
                ("total_virt", ctypes.c_ulonglong), ("free_virt", ctypes.c_ulonglong),
                ("free_ext", ctypes.c_ulonglong)]


def _times_cpu() -> tuple[int, int]:
    """(total, idle) from GetSystemTimes; the kernel time includes the idle time."""
    ft = [ctypes.c_ulonglong() for _ in range(3)]
    ctypes.windll.kernel32.GetSystemTimes(*[ctypes.byref(x) for x in ft])
    inactive, core, user = (x.value for x in ft)
    return core + user, inactive


def measure_cpu(wait: float = 0.5) -> dict:
    t1, i1 = _times_cpu()
    time.sleep(wait)
    t2, i2 = _times_cpu()
    dt = max(1, t2 - t1)
    return {"usage_pct": round(100 * (1 - (i2 - i1) / dt), 1), "cores": os.cpu_count() or 1}


def measure_ram() -> dict:
    m = _Memory()
    m.length = ctypes.sizeof(_Memory)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return {"total_mb": m.total // 2**20, "used_mb": (m.total - m.free) // 2**20,
            "usage_pct": round(100 * (m.total - m.free) / max(1, m.total), 1)}


def measure_disks(units: list[str]) -> list[dict]:
    res = []
    for u in units or ["C:\\"]:
        try:
            d = shutil.disk_usage(u)
        except OSError:
            res.append({"point": u, "error": "does not exist"})
            continue
        res.append({"point": u, "total_gb": round(d.total / 1e9, 1), "free_gb": round(d.free / 1e9, 1),
                    "usage_pct": round(100 * d.used / d.total, 1) if d.total else 0})
    return res


def report(cfg: dict) -> dict:
    return {
        "version_agent": VERSION,
        "host": socket.gethostname(),
        "uptime_s": int(ctypes.windll.kernel32.GetTickCount64() // 1000),
        "cpu": measure_cpu(),
        "ram": measure_ram(),
        "disks": measure_disks([d.strip() for d in cfg.get("DISKS", "C:\\").split(",") if d.strip()]),
    }


def listing(text: str) -> list[str]:
    return [x.strip() for x in text.split(",") if x.strip()]


def permitted(cfg: dict) -> list[str]:
    """Actions this machine accepts. Without TASKS=1 it accepts none."""
    if cfg.get("TASKS") != "1":
        return []
    requested_items = listing(cfg.get("ACTIONS", "")) or list(READING)
    res = [a for a in requested_items if a in ALL_OF and a != "terminal"]
    if cfg.get("TERMINAL") == "1":
        res.append("terminal")
    return res


def apps(cfg: dict) -> dict:
    """APPS=name=path;name2=path2: only what is on this list is opened."""
    res = {}
    for par in cfg.get("APPS", "").split(";"):
        n, _, path = par.partition("=")
        if n.strip() and path.strip():
            res[n.strip().lower()] = path.strip()
    return res


def domains(cfg: dict) -> list[str]:
    """DOMAINS=a.com,b.org: only pages of these domains (and their subdomains) are opened."""
    return [d.lower().lstrip(".") for d in listing(cfg.get("DOMAINS", "")) if HOST.match(d.strip().lstrip("."))]


def url_allowed(url: str, allowed: list[str]) -> str:
    """Empty if the URL is fine; otherwise, the reason. http/https, no credentials or line breaks."""
    from urllib.parse import urlsplit
    if len(url) > 500 or any(c in url for c in "\r\n\x00 \t"):
        return "The URL must be a single line of up to 500 characters, without spaces"
    try:
        portions = urlsplit(url)
        host = (portions.hostname or "").lower()
    except ValueError:
        return "Invalid URL"
    if portions.scheme not in ("http", "https") or not host:
        return "Only http or https addresses are opened"
    if portions.username is not None or portions.password is not None or "@" in portions.netloc:
        return "The URL can't carry a username or a password"
    if not any(host == d or host.endswith("." + d) for d in allowed):
        return f"\"{host}\" is not in this machine's DOMAINS ({', '.join(allowed) or 'empty'})"
    return ""


def url_workshop(cfg: dict) -> str:
    return (cfg.get("WORKSHOP_URL") or cfg.get("WHITE_URL", "http://192.168.1.10:8700")).strip().rstrip("/")


def path_chrome(cfg: dict) -> str:
    if cfg.get("CHROME"):
        return cfg["CHROME"]
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        path = os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")
        if os.path.exists(path):
            return path
    return "chrome.exe"


def _monitors() -> list[tuple[int, int, int, int]]:
    """Windows monitors as (x, y, width, height); the main one first."""
    try:
        import ctypes
        from ctypes import wintypes
        listing = []
        kind = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC,
                                  ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

        def cb(_h, _d, r, _l):
            listing.append((r.contents.left, r.contents.top,
                          r.contents.right - r.contents.left, r.contents.bottom - r.contents.top))
            return 1
        ctypes.windll.user32.EnumDisplayMonitors(0, 0, kind(cb), 0)
        return sorted(listing, key=lambda m: (m[0] != 0 or m[1] != 0, m[0]))
    except Exception:
        return []


def _open_app(url: str, monitor: int) -> tuple[bool, str]:
    """Opens the URL as a full-screen app (Edge or Chrome) on the requested monitor (1 = main)."""
    base = [os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            os.environ.get("ProgramFiles", r"C:\Program Files")]
    paths = [os.path.join(b, "Microsoft", "Edge", "Application", "msedge.exe") for b in base]
    paths += [os.path.join(b, "Google", "Chrome", "Application", "chrome.exe") for b in base]
    exe = next((r for r in paths if os.path.exists(r)), None)
    if not exe:
        return False, "there is no Edge or Chrome"
    profile = os.path.join(os.environ.get("LOCALAPPDATA", "."), "WhitePanel" if monitor == 1 else f"WhitePanel{monitor}")
    command = [exe, f"--app={url}", f"--user-data-dir={profile}"]
    mons = _monitors()
    if monitor > 1 and len(mons) < monitor:
        return False, f"There are only {len(mons)} monitor(s)"
    if mons and monitor >= 1:
        x, y, _w, _h = mons[monitor - 1]
        command += [f"--window-position={x + 50},{y + 50}", "--start-fullscreen"]
    else:
        command.append("--start-fullscreen")
    try:
        subprocess.Popen(command, creationflags=0x08000000)
    except OSError as exc:
        return False, str(exc)
    return True, f"Opened in full screen (monitor {monitor}): {url}"


def _open_web(cfg: dict, action: str, url: str, trial: bool, params: dict | None = None) -> tuple[bool, str]:
    """open_url (default browser), open_workshop and open_chrome. The workshop URL is the brain's own
    (WHITE_URL), so it is accepted even if it is not in DOMAINS."""
    if action == "open_workshop":
        url = url_workshop(cfg)
        reason = url_allowed(url, [urlsplit_host(url)])
        view = str((params or {}).get("view", "workshop")).lower()
        url += "/#" + (view if view in ("assistant", "workshop", "log", "settings", "camera") else "workshop")
    else:
        reason = url_allowed(url, domains(cfg))
    if reason:
        return False, reason
    if action == "open_chrome":
        chrome = path_chrome(cfg)
        if trial:
            return True, f"I would do: open {url} in Chrome ({chrome})"
        try:
            subprocess.Popen([chrome, "--new-window", url], creationflags=0x08000000)
        except OSError as exc:
            return False, f"I couldn't open Chrome: {exc}"
        return True, f"Opened in Chrome: {url}"
    if trial:
        return True, f"I would do: open {url}"
    if action == "open_workshop":
        try:
            monitor = max(1, int((params or {}).get("monitor", 1)))
        except (TypeError, ValueError):
            monitor = 1
        ok, text = _open_app(_with_ticket(cfg, url), monitor)
        # The ticket is single-use, but we don't leave it in the text that goes back to the brain.
        text = re.sub(r"\?ticket=[\w-]+", "", text)
        if ok or "monitor" in text:
            return ok, text
    import webbrowser
    return (True, f"Opened: {url}") if webbrowser.open(url) else (False, "I couldn't open the browser")


def _with_ticket(cfg: dict, url: str) -> str:
    """Adds ?ticket=... to the panel URL: the window's profile is empty and this way it gets in without
    asking for the token. If the brain gives none, it opens anyway (the panel will ask for the token)."""
    try:
        ticket = _request(cfg, "/api/agents/ticket", {}, 5).get("ticket", "")
    except (urllib.error.URLError, OSError, ValueError):
        return url
    if not re.fullmatch(r"[\w-]{16,80}", str(ticket)):
        return url
    base, _, view = url.partition("#")
    base = base.rstrip("/")
    return f"{base}/?ticket={ticket}#{view}" if view else f"{base}/?ticket={ticket}"


def urlsplit_host(url: str) -> str:
    from urllib.parse import urlsplit
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def _run(command: list[str], wait: int = 30) -> tuple[bool, str]:
    try:
        r = subprocess.run(command, capture_output=True, text=True, timeout=wait,
                           errors="replace", creationflags=0x08000000)  # no window
    except subprocess.TimeoutExpired:
        return False, f"It took more than {wait} s"
    except OSError as exc:
        return False, str(exc)
    return r.returncode == 0, ((r.stdout or "") + (r.stderr or "")).strip()[:MAX_OUTPUT]


def _package(install: bool, name: str, trial: bool) -> tuple[bool, str]:
    """Programs with winget, under the user's account. In a trial it only shows what it would do.
    If winget is not sure which one it is (several match), it says so and installs none."""
    if not PACKAGE.match(name):
        return False, "Invalid program name"
    base = [name, "--accept-source-agreements", "--disable-interactivity"]
    if trial:
        ok, output = _run(["winget", "show" if install else "list", *base], 90)
        return ok, f"I would do: {'install' if install else 'remove'} \"{name}\" on this PC with winget.\n{output}"[:MAX_OUTPUT]
    if install:
        return _run(["winget", "install", *base, "--source", "winget", "--silent",
                          "--accept-package-agreements"], 900)
    return _run(["winget", "uninstall", *base, "--silent"], 900)


def do_task(cfg: dict, task: dict) -> tuple[bool, str]:
    action = task.get("action", "")
    params = task.get("params") if isinstance(task.get("params"), dict) else {}
    trial = bool(task.get("trial"))
    if action not in permitted(cfg):
        return False, f"This machine does not allow \"{action}\" (ACTIONS={','.join(permitted(cfg))})"
    if action == "disk_space":
        return True, "; ".join(f"{d['point']}: {d['free_gb']} GB free of {d['total_gb']} ({d['usage_pct']}%)"
                               if "total_gb" in d else f"{d['point']}: {d['error']}"
                               for d in measure_disks(listing(cfg.get("DISKS", "C:\\"))))
    if action == "ping":
        host = str(params.get("host", ""))
        if not HOST.match(host):
            return False, "Invalid host"
        return _run(["ping", "-n", "3", "-w", "2000", host], 20)
    if action in ("install_package", "uninstall_package"):
        return _package(action == "install_package", str(params.get("package", "")).strip(), trial)
    if action == "open_app":
        name = str(params.get("app", "")).lower()
        path = apps(cfg).get(name)
        if not path:
            return False, f"\"{name}\" is not in this machine's APPS list ({', '.join(apps(cfg)) or 'empty'})"
        if trial:
            return True, f"I would do: open {path}"
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except OSError as exc:
            return False, str(exc)
        return True, f"Opened {name}"
    if action in ("open_url", "open_workshop", "open_chrome"):
        return _open_web(cfg, action, str(params.get("url", "")).strip(), trial, params)
    if action == "terminal":
        command = str(params.get("command", ""))
        if not command or len(command) > 500 or "\n" in command:
            return False, "Invalid command"
        if trial:
            return True, f"I would do in PowerShell: {command}"
        return _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command], 60)
    if action == "lock_machine":
        if trial:
            return True, "I would do: lock the session"
        ok = bool(ctypes.windll.user32.LockWorkStation())
        return ok, "Session locked" if ok else "I couldn't lock it (is nobody logged in?)"
    if action == "change_system":
        return change_system(str(params.get("system", "")).lower(), trial)
    # Power: answers the brain first and acts a few seconds later.
    command = {"turn_off_machine": ["shutdown", "/s", "/t", str(WAIT_POWER)],
             "restart_machine": ["shutdown", "/r", "/t", str(WAIT_POWER)],
             "suspend_machine": ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"]}[action]
    if trial:
        return True, "I would do: " + " ".join(command)
    ok, text = _run(command, 15)
    return ok, text or f"Done in {WAIT_POWER} s"


def change_system(system: str, trial: bool) -> tuple[bool, str]:
    """Restarts into Fedora just for the next boot (bcdedit /set {fwbootmgr} bootsequence)."""
    if system == "windows":
        return True, "You are already in Windows; nothing to do"
    if system != "fedora":
        return False, "Invalid system (it can be: windows, fedora)"
    ok, text = _run(["bcdedit", "/enum", "firmware"], 15)
    if not ok:
        return False, "I couldn't read the boot entries (is the agent running as administrator?)"
    guid = None
    for block in re.split(r"\r?\n\r?\n", text):
        if "fedora" in block.lower():
            m = re.search(r"identifier\s+(\{[0-9a-fA-F-]{36}\})", block, re.I) or \
                re.search(r"(\{[0-9a-fA-F-]{36}\})", block)
            if m:
                guid = m.group(1)
                break
    if not guid:
        return False, "I can't find the Fedora entry in the UEFI boot menu"
    if trial:
        return True, f"I would do: bootsequence {guid} and restart"
    ok, text = _run(["bcdedit", "/set", "{fwbootmgr}", "bootsequence", guid], 15)
    if not ok:
        return False, f"I couldn't set the boot entry: {text}"
    ok, text = _run(["shutdown", "/r", "/t", str(WAIT_POWER)], 15)
    return ok, text or f"Restarting into Fedora in {WAIT_POWER} s"


def _request(cfg: dict, path: str, body: dict | None = None, wait: int = 15) -> dict:
    req = urllib.request.Request(
        cfg.get("WHITE_URL", "http://192.168.1.10:8700").rstrip("/") + path,
        data=json.dumps(body).encode() if body is not None else None,
        method="POST" if body is not None else "GET",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {cfg['AGENT_TOKEN']}"})
    with urllib.request.urlopen(req, timeout=wait) as r:
        return json.loads(r.read())


def attend(cfg: dict, tasks: list) -> None:
    for t in tasks if isinstance(tasks, list) else []:
        if not isinstance(t, dict) or "id" not in t:
            continue
        try:
            ok, output = do_task(cfg, t)
        except Exception as exc:  # a broken task does not bring the agent down
            ok, output = False, f"Error in the agent: {exc}"
        try:
            _request(cfg, f"/api/agents/tasks/{int(t['id'])}/result", {"ok": ok, "output": output})
        except (urllib.error.URLError, OSError, ValueError) as exc:
            print(f"I couldn't return task {t['id']}: {exc}", file=sys.stderr)


def wait_for_tasks(cfg: dict, seconds: float) -> None:
    """Long poll: the brain holds the request until there is a task (it arrives in <1 s)."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        t0 = time.monotonic()
        wait = int(min(20, max(0, end - t0 - 1)))
        try:
            attend(cfg, _request(cfg, f"/api/agents/tasks?wait={wait}", wait=15 + wait).get("tasks"))
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):  # shared token: the brain gives it no tasks
                time.sleep(max(0.0, end - time.monotonic()))
                return
        except (urllib.error.URLError, OSError, ValueError):
            pass
        if time.monotonic() - t0 < 2:
            time.sleep(min(5.0, max(0.0, end - time.monotonic())))


def update(cfg: dict, me: Path) -> bool:
    """Updates itself: asks the brain for the latest version and, if it is different and valid, replaces this file.
    Returns True if it changed it (the main loop notices and restarts).
    Leaves a copy in .bak; if the new code does not compile or does not match its hash, it touches nothing."""
    if cfg.get("SELF_UPDATE", "1") != "1":
        return False
    try:
        r = _request(cfg, "/api/agents/software/windows")
    except (urllib.error.URLError, OSError, ValueError):
        return False
    code, fingerprint = r.get("code"), r.get("sha256")
    if not isinstance(code, str) or not isinstance(fingerprint, str):
        return False
    data = code.encode("utf-8")
    if hashlib.sha256(data).hexdigest() != fingerprint or hashlib.sha256(me.read_bytes()).hexdigest() == fingerprint:
        return False
    if f'VERSION = "{r.get("version")}"' not in code or "def main()" not in code:
        return False
    try:
        compile(code, "windows_agent.py", "exec")           # it must at least be valid Python
    except SyntaxError:
        return False
    new = me.with_suffix(".new")
    new.write_bytes(data)
    shutil.copy2(me, me.with_suffix(".bak"))
    os.replace(new, me)
    return True


def send(cfg: dict, inf: dict) -> dict:
    return _request(cfg, "/api/agents/report", {
        "machine": cfg["MACHINE"], "report": inf,
        "log": {"system": "Windows", "version": VERSION, "capacities": permitted(cfg)}})


def main() -> int:
    ap = argparse.ArgumentParser(description="White status agent (Windows)")
    ap.add_argument("--config", required=True)
    ap.add_argument("--show", action="store_true", help="print the report without sending it")
    args = ap.parse_args()
    cfg = read_config(args.config)
    if args.show:
        print(json.dumps(report(cfg), indent=2, ensure_ascii=False))
        return 0
    for key in ("MACHINE", "AGENT_TOKEN"):
        if not cfg.get(key):
            print(f"{key} is missing in {args.config}", file=sys.stderr)
            return 2
    interval = max(30, int(cfg.get("INTERVAL", "120")))
    me = Path(__file__).resolve()
    stamp = me.stat().st_mtime
    next_up = 0.0
    while True:
        if time.monotonic() >= next_up:       # looks for a new version in the brain, at most every 10 min
            next_up = time.monotonic() + 600
            update(cfg, me)
        if me.stat().st_mtime != stamp:       # the White app has left a new version: start it
            subprocess.Popen([sys.executable, str(me), *sys.argv[1:]])
            return 0
        try:
            r = send(cfg, report(cfg))
            attend(cfg, r.get("tasks"))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            print(f"I couldn't send the report: {exc}", file=sys.stderr)
        if cfg.get("TASKS") == "1":
            wait_for_tasks(cfg, interval)
        else:
            time.sleep(interval)


if __name__ == "__main__":
    sys.exit(main())
