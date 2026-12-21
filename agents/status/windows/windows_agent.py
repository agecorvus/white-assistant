"""Agente de White para Windows: informa y, si se autoriza, hace tareas.

Solo biblioteca estándar de Python 3. Manda al cerebro CPU, RAM, discos y tiempo
encendido cada INTERVALO segundos. No instala nada ni cambia nada en el equipo.

Configuración (fichero KEY=valor, ver agente.env.example en esta carpeta):
  WHITE_URL, AGENTE_TOKEN, EQUIPO, DISCOS=C:\\, INTERVALO=120
  TAREAS=1 (atiende tareas), ACCIONES=lista, APPS=nombre=ruta;...,
  DOMINIOS=dominio,dominio (páginas que puede abrir abrir_url/abrir_chrome; vacío = ninguna),
  TALLER_URL=(opcional, por defecto WHITE_URL), CHROME=ruta de chrome.exe (opcional), TERMINAL=1 (PowerShell, además autorizada en el panel)
Probar sin enviar:  python agente_windows.py --config agente.env --mostrar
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

# Misma lista cerrada que el cerebro (brain/white/flota.py). Lo que no esté aquí
# y en ACCIONES= del fichero de configuración, no se hace.
READING = ("disk_space", "ping")
CHANGE = ("turn_off_machine", "restart_machine", "suspend_machine", "lock_machine", "open_app", "open_url", "open_workshop", "open_chrome",
          "change_system",
          "install_package", "uninstall_package")
ALL_OF = READING + CHANGE + ("terminal",)
HOST = re.compile(r"^[A-Za-z0-9.-]{1,80}$")
NAME = re.compile(r"^[A-Za-z0-9@._:-]{1,80}$")
MAX_OUTPUT = 4000
PACKAGE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._+-]{0,60}$")   # nunca empieza por «-»
WAIT_POWER = 10   # s entre contestar al cerebro y apagar/reiniciar


def read_config(path: str) -> dict:
    cfg = {}
    with open(path, encoding="utf-8-sig") as f:   # el Bloc de notas añade BOM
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
    """(total, inactivo) de GetSystemTimes; el tiempo de núcleo incluye el inactivo."""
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
            res.append({"point": u, "error": "no existe"})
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
    """Acciones que este equipo acepta. Sin TAREAS=1 no acepta ninguna."""
    if cfg.get("TASKS") != "1":
        return []
    requested_items = listing(cfg.get("ACTIONS", "")) or list(READING)
    res = [a for a in requested_items if a in ALL_OF and a != "terminal"]
    if cfg.get("TERMINAL") == "1":
        res.append("terminal")
    return res


def apps(cfg: dict) -> dict:
    """APPS=nombre=ruta;nombre2=ruta2: solo se abre lo que está en esta lista."""
    res = {}
    for par in cfg.get("APPS", "").split(";"):
        n, _, path = par.partition("=")
        if n.strip() and path.strip():
            res[n.strip().lower()] = path.strip()
    return res


def domains(cfg: dict) -> list[str]:
    """DOMINIOS=a.com,b.org: solo se abren páginas de estos dominios (y sus subdominios)."""
    return [d.lower().lstrip(".") for d in listing(cfg.get("DOMAINS", "")) if HOST.match(d.strip().lstrip("."))]


def url_allowed(url: str, allowed: list[str]) -> str:
    """Vacío si la URL vale; si no, el motivo. http/https, sin credenciales ni saltos de línea."""
    from urllib.parse import urlsplit
    if len(url) > 500 or any(c in url for c in "\r\n\x00 \t"):
        return "La URL debe ser una sola línea de hasta 500 caracteres, sin espacios"
    try:
        portions = urlsplit(url)
        host = (portions.hostname or "").lower()
    except ValueError:
        return "URL no válida"
    if portions.scheme not in ("http", "https") or not host:
        return "Solo se abren direcciones http o https"
    if portions.username is not None or portions.password is not None or "@" in portions.netloc:
        return "La URL no puede llevar usuario ni contraseña"
    if not any(host == d or host.endswith("." + d) for d in allowed):
        return f"«{host}» no está en DOMINIOS de este equipo ({', '.join(allowed) or 'vacía'})"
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
    """Monitores de Windows como (x, y, ancho, alto); el principal primero."""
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
    """Abre la URL como aplicación a pantalla completa (Edge o Chrome) en el monitor pedido (1 = principal)."""
    base = [os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            os.environ.get("ProgramFiles", r"C:\Program Files")]
    paths = [os.path.join(b, "Microsoft", "Edge", "Application", "msedge.exe") for b in base]
    paths += [os.path.join(b, "Google", "Chrome", "Application", "chrome.exe") for b in base]
    exe = next((r for r in paths if os.path.exists(r)), None)
    if not exe:
        return False, "no hay Edge ni Chrome"
    profile = os.path.join(os.environ.get("LOCALAPPDATA", "."), "WhitePanel" if monitor == 1 else f"WhitePanel{monitor}")
    command = [exe, f"--app={url}", f"--user-data-dir={profile}"]
    mons = _monitors()
    if monitor > 1 and len(mons) < monitor:
        return False, f"Solo hay {len(mons)} monitor(es)"
    if mons and monitor >= 1:
        x, y, _w, _h = mons[monitor - 1]
        command += [f"--window-position={x + 50},{y + 50}", "--start-fullscreen"]
    else:
        command.append("--start-fullscreen")
    try:
        subprocess.Popen(command, creationflags=0x08000000)
    except OSError as exc:
        return False, str(exc)
    return True, f"Abierto en pantalla completa (monitor {monitor}): {url}"


def _open_web(cfg: dict, action: str, url: str, trial: bool, params: dict | None = None) -> tuple[bool, str]:
    """abrir_url (navegador predeterminado), abrir_taller y abrir_chrome. La URL del taller es la del
    propio cerebro (WHITE_URL), así que se acepta aunque no esté en DOMINIOS."""
    if action == "open_workshop":
        url = url_workshop(cfg)
        reason = url_allowed(url, [urlsplit_host(url)])
        view = str((params or {}).get("view", "workshop")).lower()
        url += "/#" + (view if view in ("asistente", "workshop", "log", "settings", "camera") else "workshop")
    else:
        reason = url_allowed(url, domains(cfg))
    if reason:
        return False, reason
    if action == "open_chrome":
        chrome = path_chrome(cfg)
        if trial:
            return True, f"Haría: abrir {url} en Chrome ({chrome})"
        try:
            subprocess.Popen([chrome, "--new-window", url], creationflags=0x08000000)
        except OSError as exc:
            return False, f"No pude abrir Chrome: {exc}"
        return True, f"Abierto en Chrome: {url}"
    if trial:
        return True, f"Haría: abrir {url}"
    if action == "open_workshop":
        try:
            monitor = max(1, int((params or {}).get("monitor", 1)))
        except (TypeError, ValueError):
            monitor = 1
        ok, text = _open_app(_with_ticket(cfg, url), monitor)
        # El ticket es de un solo uso, pero no lo dejamos en el texto que vuelve al cerebro.
        text = re.sub(r"\?ticket=[\w-]+", "", text)
        if ok or "monitor" in text:
            return ok, text
    import webbrowser
    return (True, f"Abierto: {url}") if webbrowser.open(url) else (False, "No pude abrir el navegador")


def _with_ticket(cfg: dict, url: str) -> str:
    """Añade ?ticket=… a la URL del panel: el perfil de la ventana está vacío y así entra sin
    pedir el token. Si el cerebro no lo da, se abre igual (el panel pedirá el token)."""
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
                           errors="replace", creationflags=0x08000000)  # sin ventana
    except subprocess.TimeoutExpired:
        return False, f"Tardó más de {wait} s"
    except OSError as exc:
        return False, str(exc)
    return r.returncode == 0, ((r.stdout or "") + (r.stderr or "")).strip()[:MAX_OUTPUT]


def _package(install: bool, name: str, trial: bool) -> tuple[bool, str]:
    """Programas con winget, con la cuenta del usuario. En prueba solo se enseña qué se haría.
    Si winget no sabe cuál es (hay varios), lo dice y no instala ninguno."""
    if not PACKAGE.match(name):
        return False, "Nombre de programa no válido"
    base = [name, "--accept-source-agreements", "--disable-interactivity"]
    if trial:
        ok, output = _run(["winget", "show" if install else "list", *base], 90)
        return ok, f"Haría: {'install' if install else 'remove'} «{name}» en este PC con winget.\n{output}"[:MAX_OUTPUT]
    if install:
        return _run(["winget", "install", *base, "--source", "winget", "--silent",
                          "--accept-package-agreements"], 900)
    return _run(["winget", "uninstall", *base, "--silent"], 900)


def do_task(cfg: dict, task: dict) -> tuple[bool, str]:
    action = task.get("action", "")
    params = task.get("params") if isinstance(task.get("params"), dict) else {}
    trial = bool(task.get("trial"))
    if action not in permitted(cfg):
        return False, f"Este equipo no permite «{action}» (ACCIONES={','.join(permitted(cfg))})"
    if action == "disk_space":
        return True, "; ".join(f"{d['point']}: {d['free_gb']} GB libres de {d['total_gb']} ({d['usage_pct']} %)"
                               if "total_gb" in d else f"{d['point']}: {d['error']}"
                               for d in measure_disks(listing(cfg.get("DISKS", "C:\\"))))
    if action == "ping":
        host = str(params.get("host", ""))
        if not HOST.match(host):
            return False, "Host no válido"
        return _run(["ping", "-n", "3", "-w", "2000", host], 20)
    if action in ("install_package", "uninstall_package"):
        return _package(action == "install_package", str(params.get("package", "")).strip(), trial)
    if action == "open_app":
        name = str(params.get("app", "")).lower()
        path = apps(cfg).get(name)
        if not path:
            return False, f"«{name}» no está en la lista APPS de este equipo ({', '.join(apps(cfg)) or 'vacía'})"
        if trial:
            return True, f"Haría: abrir {path}"
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except OSError as exc:
            return False, str(exc)
        return True, f"Abierto {name}"
    if action in ("open_url", "open_workshop", "open_chrome"):
        return _open_web(cfg, action, str(params.get("url", "")).strip(), trial, params)
    if action == "terminal":
        command = str(params.get("command", ""))
        if not command or len(command) > 500 or "\n" in command:
            return False, "Orden no válida"
        if trial:
            return True, f"Haría en PowerShell: {command}"
        return _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command], 60)
    if action == "lock_machine":
        if trial:
            return True, "Haría: bloquear la sesión"
        ok = bool(ctypes.windll.user32.LockWorkStation())
        return ok, "Sesión bloqueada" if ok else "No pude bloquear (¿no hay sesión iniciada?)"
    if action == "change_system":
        return change_system(str(params.get("system", "")).lower(), trial)
    # Energía: contesta al cerebro y actúa pasados unos segundos.
    command = {"turn_off_machine": ["shutdown", "/s", "/t", str(WAIT_POWER)],
             "restart_machine": ["shutdown", "/r", "/t", str(WAIT_POWER)],
             "suspend_machine": ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"]}[action]
    if trial:
        return True, "Haría: " + " ".join(command)
    ok, text = _run(command, 15)
    return ok, text or f"Hecho en {WAIT_POWER} s"


def change_system(system: str, trial: bool) -> tuple[bool, str]:
    """Reinicia en Fedora solo la próxima vez (bcdedit /set {fwbootmgr} bootsequence)."""
    if system == "windows":
        return True, "Ya estás en Windows; no hago nada"
    if system != "fedora":
        return False, "Sistema no válido (puede ser: windows, fedora)"
    ok, text = _run(["bcdedit", "/enum", "firmware"], 15)
    if not ok:
        return False, "No pude leer las entradas de arranque (¿el agente va como administrador?)"
    guid = None
    for block in re.split(r"\r?\n\r?\n", text):
        if "fedora" in block.lower():
            m = re.search(r"identifier\s+(\{[0-9a-fA-F-]{36}\})", block, re.I) or \
                re.search(r"(\{[0-9a-fA-F-]{36}\})", block)
            if m:
                guid = m.group(1)
                break
    if not guid:
        return False, "No encuentro la entrada de Fedora en el arranque UEFI"
    if trial:
        return True, f"Haría: bootsequence {guid} y reiniciar"
    ok, text = _run(["bcdedit", "/set", "{fwbootmgr}", "bootsequence", guid], 15)
    if not ok:
        return False, f"No pude fijar el arranque: {text}"
    ok, text = _run(["shutdown", "/r", "/t", str(WAIT_POWER)], 15)
    return ok, text or f"Reiniciando en Fedora en {WAIT_POWER} s"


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
        except Exception as exc:  # una tarea rota no tumba el agente
            ok, output = False, f"Error en el agente: {exc}"
        try:
            _request(cfg, f"/api/agents/tasks/{int(t['id'])}/result", {"ok": ok, "output": output})
        except (urllib.error.URLError, OSError, ValueError) as exc:
            print(f"No he podido devolver la tarea {t['id']}: {exc}", file=sys.stderr)


def wait_for_tasks(cfg: dict, seconds: float) -> None:
    """Sondeo largo: el cerebro retiene la petición hasta que hay una tarea (llega en <1 s)."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        t0 = time.monotonic()
        wait = int(min(20, max(0, end - t0 - 1)))
        try:
            attend(cfg, _request(cfg, f"/api/agents/tasks?wait={wait}", wait=15 + wait).get("tasks"))
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):  # token común: no le da tareas
                time.sleep(max(0.0, end - time.monotonic()))
                return
        except (urllib.error.URLError, OSError, ValueError):
            pass
        if time.monotonic() - t0 < 2:
            time.sleep(min(5.0, max(0.0, end - time.monotonic())))


def update(cfg: dict, yo: Path) -> bool:
    """Se actualiza solo: pide al cerebro la última versión y, si es distinta y válida, sustituye este fichero.
    Devuelve True si lo ha cambiado (el bucle principal detecta el cambio y se reinicia).
    Deja copia en .bak; si lo nuevo no compila o no coincide con su huella, no toca nada."""
    if cfg.get("AUTOACTUALIZAR", "1") != "1":
        return False
    try:
        r = _request(cfg, "/api/agents/software/windows")
    except (urllib.error.URLError, OSError, ValueError):
        return False
    code, fingerprint = r.get("code"), r.get("sha256")
    if not isinstance(code, str) or not isinstance(fingerprint, str):
        return False
    data = code.encode("utf-8")
    if hashlib.sha256(data).hexdigest() != fingerprint or hashlib.sha256(yo.read_bytes()).hexdigest() == fingerprint:
        return False
    if f'VERSION = "{r.get("version")}"' not in code or "def main()" not in code:
        return False
    try:
        compile(code, "windows_agent.py", "exec")           # que al menos sea Python válido
    except SyntaxError:
        return False
    new = yo.with_suffix(".new")
    new.write_bytes(data)
    shutil.copy2(yo, yo.with_suffix(".bak"))
    os.replace(new, yo)
    return True


def send(cfg: dict, inf: dict) -> dict:
    return _request(cfg, "/api/agents/report", {
        "machine": cfg["MACHINE"], "report": inf,
        "log": {"system": "Windows", "version": VERSION, "capacities": permitted(cfg)}})


def main() -> int:
    ap = argparse.ArgumentParser(description="Agente de estado de White (Windows)")
    ap.add_argument("--config", required=True)
    ap.add_argument("--show", action="store_true", help="imprimir el informe sin enviarlo")
    args = ap.parse_args()
    cfg = read_config(args.config)
    if args.show:
        print(json.dumps(report(cfg), indent=2, ensure_ascii=False))
        return 0
    for key in ("MACHINE", "AGENT_TOKEN"):
        if not cfg.get(key):
            print(f"Falta {key} en {args.config}", file=sys.stderr)
            return 2
    interval = max(30, int(cfg.get("INTERVAL", "120")))
    yo = Path(__file__).resolve()
    stamp = yo.stat().st_mtime
    next_up = 0.0
    while True:
        if time.monotonic() >= next_up:       # busca versión nueva en el cerebro, como mucho cada 10 min
            next_up = time.monotonic() + 600
            update(cfg, yo)
        if yo.stat().st_mtime != stamp:       # la app de White ha dejado una versión nueva: arrancarla
            subprocess.Popen([sys.executable, str(yo), *sys.argv[1:]])
            return 0
        try:
            r = send(cfg, report(cfg))
            attend(cfg, r.get("tasks"))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            print(f"No he podido enviar el informe: {exc}", file=sys.stderr)
        if cfg.get("TASKS") == "1":
            wait_for_tasks(cfg, interval)
        else:
            time.sleep(interval)


if __name__ == "__main__":
    sys.exit(main())
