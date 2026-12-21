#!/usr/bin/env python3
"""Agente de estado de White.

Mide CPU, RAM, temperatura, discos, servicios, contenedores y pools ZFS
del equipo donde corre y se lo envía al cerebro. Solo usa la biblioteca
estándar de Python 3 (nada que instalar) y lee /proc y /sys: no cambia nada
en el equipo.

Uso:
  agente_estado.py --config /etc/white-agente.env            # bucle (systemd)
  agente_estado.py --config agente.env --una-vez              # una vez (cron)
  agente_estado.py --config agente.env --mostrar              # solo imprime, no envía

Fichero de configuración (KEY=valor, permisos 600; el token NO va en la
línea de órdenes para que no se vea con «ps»):
  WHITE_URL=http://192.168.1.10:8700
  AGENTE_TOKEN=...                  # el mismo que en el .env del cerebro
  EQUIPO=pihole                     # mismo nombre que en EQUIPOS del cerebro
  DISCOS=/,/var                     # puntos de montaje a vigilar
  SERVICIOS=pihole-FTL,tailscaled   # unidades de systemd a vigilar
  DOCKER=0                          # 1 = listar contenedores (necesita permiso)
  ZFS=0                             # 1 = salud y ocupación de los pools
  DIR_EXTRA=/var/lib/white-agente/extra   # JSON de otros programas (bots)
  INTERVALO=60                      # segundos entre informes en modo bucle
  ACCIONES=...,encender_equipo     # solo en pihole: Wake-on-LAN (con prueba previa y confirmación)
  ARP=0                             # 1 = mandar la tabla ARP (dispositivos de la red, solo lectura)

Tareas (fase 2 bis). Solo con el token PROPIO del equipo (se genera en el
panel); con el común el agente solo manda informes:
  ACCIONES=estado_servicio,espacio_disco    # lista blanca local (ver ACCIONES abajo)
  TERMINAL=0                        # 1 = admite órdenes libres (además hay que autorizarlo en el panel)
  TAREAS=1                          # en bucle: preguntar por tareas cada SONDEO segundos
  SONDEO=15
  ESPERA_TAREAS=0                   # con --una-vez: segundos que sigue atento a tareas (cron)
  ESPERA_ENERGIA=10                 # PC: segundos entre contestar y apagar/reiniciar
  ENTRADA_WINDOWS=...               # PC: entrada de GRUB de Windows (si no, se busca sola)

Las acciones que cambian algo llegan siempre primero en modo de prueba: el
agente dice qué haría y cómo está ahora, sin tocar nada.

Energía (fase 4, PC con Fedora; se instala con «instalar.sh PC ... --pc»):
apagar_equipo, reiniciar_equipo, suspender_equipo y cambiar_sistema
(windows|fedora). El agente sigue sin privilegios: una regla de polkit le deja
solo eso, y el cambio de sistema lo hace la unidad de root
white-choose-boot@<sistema>.service (grub2-reboot). Se ejecutan
ESPERA_ENERGIA segundos después de contestar, para que el resultado llegue.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import hmac
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = "5"


# ---------- configuración ----------

def read_config(path: str) -> dict:
    cfg = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                cfg[key.strip()] = value.strip().strip('"').strip("'")
    return cfg


def listing(text: str) -> list[str]:
    return [t.strip() for t in (text or "").split(",") if t.strip()]


# ---------- medidas ----------

def times_cpu() -> tuple[int, int]:
    with open("/proc/stat") as f:
        fields = [int(x) for x in f.readline().split()[1:]]
    inactive = fields[3] + (fields[4] if len(fields) > 4 else 0)  # idle + iowait
    return sum(fields), inactive


def measure_cpu(wait: float = 0.5) -> dict:
    total1, inact1 = times_cpu()
    time.sleep(wait)
    total2, inact2 = times_cpu()
    dt = max(1, total2 - total1)
    loading = os.getloadavg()
    return {
        "usage_pct": round(100 * (1 - (inact2 - inact1) / dt), 1),
        "loading_1m": round(loading[0], 2),
        "loading_5m": round(loading[1], 2),
        "cores": os.cpu_count() or 1,
    }


def measure_ram() -> dict:
    data = {}
    with open("/proc/meminfo") as f:
        for line in f:
            name, value = line.split(":", 1)
            data[name] = int(value.split()[0])  # kB
    total = data.get("MemTotal", 1)
    available = data.get("MemAvailable", data.get("MemFree", 0))
    result = {
        "total_mb": total // 1024,
        "used_mb": (total - available) // 1024,
        "usage_pct": round(100 * (total - available) / total, 1),
    }
    # En TrueNAS la caché de ZFS (ARC) cuenta como usada pero se libera sola.
    arc = "/proc/spl/kstat/zfs/arcstats"
    if os.path.exists(arc):
        with open(arc) as f:
            for line in f:
                portions = line.split()
                if portions and portions[0] == "size":
                    arc_mb = int(portions[2]) // (1024 * 1024)
                    result["arc_mb"] = arc_mb
                    used = max(0, result["used_mb"] - arc_mb)
                    result["used_mb"] = used
                    result["usage_pct"] = round(100 * used / (total // 1024), 1)
    return result


# Sensores fiables por tipo. Otros (p. ej., «gigabyte_wmi») dan lecturas
# sin sentido en algunas placas, así que se ignoran.
SENSORS_CPU = {"coretemp", "k10temp", "zenpower", "cpu_thermal", "x86_pkg_temp"}
SENSORS_DISK = {"drivetemp", "nvme"}


def read_sensors() -> list[tuple[str, float]]:
    """(tipo de sensor, °C) de hwmon y de las zonas térmicas."""
    res = []
    for path in glob.glob("/sys/class/hwmon/hwmon*/temp*_input"):
        res.append((path, os.path.join(os.path.dirname(path), "name")))
    for path in glob.glob("/sys/class/thermal/thermal_zone*/temp"):
        res.append((path, os.path.join(os.path.dirname(path), "type")))
    readings = []
    for path, path_name in res:
        try:
            with open(path_name) as f:
                kind = f.read().strip()
            with open(path) as f:
                v = int(f.read().strip()) / 1000
        except (OSError, ValueError):
            continue
        if 0 < v < 150:
            readings.append((kind, v))
    return readings


def measure_temperatures() -> tuple[float | None, float | None]:
    """(CPU, discos): la más alta de cada grupo. Sin sensor de CPU, usa ACPI."""
    readings = read_sensors()
    cpu = [v for t, v in readings if t in SENSORS_CPU] or [v for t, v in readings if t == "acpitz"]
    disks = [v for t, v in readings if t in SENSORS_DISK]
    return (round(max(cpu), 1) if cpu else None, round(max(disks), 1) if disks else None)


def measure_disks(points: list[str]) -> list[dict]:
    disks = []
    for point in points or ["/"]:
        try:
            u = shutil.disk_usage(point)
        except OSError:
            disks.append({"point": point, "error": "no existe"})
            continue
        disks.append({
            "point": point,
            "total_gb": round(u.total / 1e9, 1),
            "free_gb": round(u.free / 1e9, 1),
            "usage_pct": round(100 * u.used / u.total, 1) if u.total else 0,
        })
    return disks


def run(command: list[str], wait: int = 10) -> str | None:
    try:
        r = subprocess.run(command, capture_output=True, text=True, timeout=wait)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 or r.stdout else None


FOLDERS_UNITS = ("/etc/systemd/system", "/run/systemd/system", "/lib/systemd/system", "/usr/lib/systemd/system")


def _status_by_cgroup(name: str) -> str:
    """Sin hablar con systemd (con el aislamiento del agente systemctl no conecta): «active» si el
    servicio tiene procesos en su cgroup, «inactive» si su unidad existe y no los tiene, y
    «desconocido» si no es un servicio del sistema (por ejemplo, uno de usuario)."""
    unit = name if "." in name else name + ".service"
    if not any(os.path.exists(os.path.join(c, unit)) for c in FOLDERS_UNITS):
        return "unknown"
    try:
        with open(f"/sys/fs/cgroup/system.slice/{unit}/cgroup.procs") as f:
            return "active" if f.read().strip() else "inactive"
    except OSError:
        return "inactive"


def measure_services(names: list[str]) -> list[dict]:
    res = []
    for n in names:
        output = (run(["systemctl", "is-active", n]) or "").strip()
        res.append({"name": n, "status": output or _status_by_cgroup(n)})
    return res


def measure_containers() -> list[dict]:
    output = run(["docker", "ps", "-a", "--format", "{{.Names}}\t{{.Status}}"])
    if output is None:
        return [{"name": "docker", "status": "no puedo consultarlo"}]
    res = []
    for line in output.splitlines():
        name, _, status = line.partition("\t")
        res.append({"name": name, "status": status})
    return res


def measure_pools() -> list[dict]:
    output = run(["zpool", "list", "-H", "-p", "-o", "name,health,size,alloc"])
    if output is None:
        return []
    res = []
    for line in output.splitlines():
        name, health, tam, used = line.split("\t")
        tam, used = int(tam), int(used)
        res.append({"name": name, "health": health, "total_gb": round(tam / 1e9, 1),
                    "usage_pct": round(100 * used / tam, 1) if tam else 0})
    return res


def read_extra(directory: str) -> list[dict]:
    """JSON que dejan otros programas (p. ej., los bots de trading)."""
    res = []
    for path in sorted(glob.glob(os.path.join(directory, "*.json")))[:20]:
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                data.setdefault("name", os.path.basename(path)[:-5])
                data["age_s"] = int(time.time() - os.path.getmtime(path))
                res.append(data)
        except (OSError, ValueError):
            res.append({"name": os.path.basename(path), "status": "JSON ilegible"})
    return res


def read_arp(path: str = "/proc/net/arp", maximum: int = 256) -> list[dict]:
    """Vecinos de la red que el sistema ya conoce (IP y MAC). Pasivo: no envía nada.

    Formato de /proc/net/arp:
      IP address  HW type  Flags  HW address  Mask  Device
    Flags 0x2 = entrada completa; las incompletas (0x0) no tienen MAC útil.
    """
    neighbors = []
    try:
        with open(path, encoding="ascii", errors="replace") as f:
            next(f, None)  # cabecera
            for line in f:
                fields = line.split()
                if len(fields) < 6:
                    continue
                ip, _kind, flags, mac, _mask, interface = fields[:6]
                try:
                    full = int(flags, 16) & 0x2
                except ValueError:
                    continue
                if full and mac != "00:00:00:00:00:00":
                    neighbors.append({"ip": ip, "mac": mac.lower(), "interface": interface})
                if len(neighbors) >= maximum:
                    break
    except OSError:
        return []
    return neighbors


def measure_boot() -> int:
    with open("/proc/uptime") as f:
        return int(float(f.read().split()[0]))


def report(cfg: dict) -> dict:
    temp_cpu, temp_disks = measure_temperatures()
    inf = {
        "version_agent": VERSION,
        "host": socket.gethostname(),
        "uptime_s": measure_boot(),
        "cpu": measure_cpu(),
        "ram": measure_ram(),
        "temperature_c": temp_cpu,
        "temperature_disks_c": temp_disks,
        "disks": measure_disks(listing(cfg.get("DISKS", "/"))),
    }
    if cfg.get("_loop"):  # en modo bucle el cerebro sabe cada cuánto hablo y detecta pulsos perdidos
        inf["interval_s"] = max(30, int(cfg.get("INTERVAL", "60")))
    if cfg.get("SERVICES"):
        inf["services"] = measure_services(listing(cfg["SERVICES"]))
    if cfg.get("DOCKER") == "1":
        inf["containers"] = measure_containers()
    if cfg.get("ZFS") == "1":
        inf["pools"] = measure_pools()
    if cfg.get("ARP") == "1":
        inf["neighbors"] = read_arp()
    if cfg.get("DIR_EXTRA") and os.path.isdir(cfg["DIR_EXTRA"]):
        inf["extra"] = read_extra(cfg["DIR_EXTRA"])
    return inf


# ---------- tareas (fase 2 bis) ----------

# Misma lista que en el cerebro (brain/white/flota.py). Lo que no esté aquí
# Y en ACCIONES= del fichero de configuración, no se hace.
READING = ("service_status", "service_log", "disk_space", "containers", "ping",
           "check_updates", "search_package", "catalog_apps")
POWER = ("turn_off_machine", "restart_machine", "suspend_machine", "change_system")
CHANGE = ("restart_service", "restart_container", "update_app",
           "install_package", "uninstall_package", "install_app", "turn_on_machine",
           "open_app", "open_url", "open_workshop", "open_chrome") + POWER
SYSTEMS = ("windows", "fedora")
WAIT_POWER = 10     # s entre contestar al cerebro y apagar/reiniciar
ALL_OF = READING + CHANGE + ("terminal",)
PARAMS = {"service_status": "service", "service_log": "service", "ping": "host",
          "restart_service": "service", "restart_container": "container", "update_app": "app",
          "terminal": "command", "change_system": "system",
          "search_package": "package", "install_package": "package", "uninstall_package": "package",
                   "catalog_apps": "app", "install_app": "app", "turn_on_machine": "mac",
                   "open_url": "url", "open_chrome": "url", "open_app": "app"}
MAC = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")
PACKAGE = re.compile(r"^[a-z0-9][a-z0-9+._-]{0,80}$")
WAIT_PACKAGES = 480   # s (como actualizar_app: menos que los 10 min de caducidad)
NAME = re.compile(r"^[A-Za-z0-9@._:-]{1,80}$")
HOST = re.compile(r"^[A-Za-z0-9.-]{1,80}$")
MAX_OUTPUT = 4000
CPU_IN_USAGE = 10.0       # % de CPU de los contenedores de una app a partir del cual «está en uso»
WAIT_UPDATE = 480  # s; menos que los 10 min en que el cerebro da la tarea por caducada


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


def open_web(cfg: dict, action: str, url: str, trial: bool) -> tuple[bool, str]:
    """abrir_url / abrir_chrome / abrir_taller con xdg-open (paridad con el agente de Windows)."""
    from urllib.parse import urlsplit
    if action == "open_workshop":
        url = (cfg.get("WORKSHOP_URL") or cfg.get("WHITE_URL", "http://192.168.1.10:8700")).strip().rstrip("/")
        reason = url_allowed(url, [(urlsplit(url).hostname or "").lower()])
        url += "/#workshop"
    else:
        reason = url_allowed(url, domains(cfg))
    if reason:
        return False, reason
    command = ["xdg-open", url]
    if action == "open_chrome":
        chrome = cfg.get("CHROME") or shutil.which("google-chrome") or shutil.which("chromium") or "google-chrome"
        command = [chrome, "--new-window", url]
    if trial:
        return True, "Haría: " + " ".join(command)
    try:
        subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as exc:
        return False, f"No pude abrir: {exc}"
    return True, f"Abierto: {url}"


def permitted(cfg: dict) -> list[str]:
    """Acciones que este equipo acepta. Por defecto, solo las de lectura."""
    requested_items = listing(cfg.get("ACTIONS", "")) or list(READING)
    res = [a for a in requested_items if a in ALL_OF and a != "terminal"]
    if cfg.get("TERMINAL") == "1":
        res.append("terminal")
    return res


def system() -> str:
    try:
        with open("/etc/os-release", encoding="utf-8") as f:
            for line in f:
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return sys.platform


def data_log(cfg: dict) -> dict:
    return {"system": system(), "version": VERSION, "capacities": permitted(cfg)}


def _output(command: list[str], wait: int = 30) -> tuple[bool, str]:
    try:
        r = subprocess.run(command, capture_output=True, text=True, timeout=wait)
    except FileNotFoundError:
        return False, f"No existe la orden {command[0]} en este equipo"
    except subprocess.TimeoutExpired:
        return False, f"{command[0]} tardó más de {wait} s"
    text = (r.stdout + r.stderr).strip()
    return r.returncode == 0, text[-MAX_OUTPUT:]


def _exists_service(name: str) -> bool:
    ok, text = _output(["systemctl", "show", "-p", "LoadState", "--value", name], 10)
    if ok:
        return text.strip() not in ("", "not-found")
    return _status_by_cgroup(name) != "unknown"   # systemctl no conecta: se mira la unidad en disco


def _reason_service(name: str) -> str:
    """Por qué no se encuentra un servicio: lo que contesta systemctl (para diagnosticar el aislamiento)."""
    ok, text = _output(["systemctl", "show", "-p", "LoadState", "--value", name], 10)
    return f" (systemctl: {'ok' if ok else 'falló'}: {text[:160] or 'sin salida'})"


def _status_container(name: str) -> str | None:
    ok, text = _output(["docker", "inspect", "-f", "{{.State.Status}}", name], 15)
    return text.strip() if ok else None


# ---------- mantenimiento de apps del TrueNAS ----------
# Las apps del TrueNAS (contenedores ix-*) se actualizan SIEMPRE por su
# middleware (midclt): hace snapshot del volumen de la app y deja volver atrás
# con app.rollback. Actualizarlas a mano con docker las rompería.

def _midclt(*args: str, wait: int = 60):
    ok, text = _output(["midclt", "call", *args], wait)
    if not ok:
        return None, text
    try:
        return json.loads(text or "null"), ""
    except ValueError:
        return None, text


def _apps() -> tuple[list[dict] | None, str]:
    return _midclt("app.query", "[]", json.dumps({"select": ["name", "state", "upgrade_available", "version", "human_version"]}))


def _summary_upgrade(app: str) -> str:
    """«2026.11.2_2.0.43 → 2026.12.0_2.0.44. Cambios: …» (qué ha cambiado)."""
    r, _ = _midclt("app.upgrade_summary", app)
    if not isinstance(r, dict):
        return "no sé a qué versión"
    changes = re.sub(r"\s+", " ", str(r.get("changelog") or "")).strip()
    text = f"a {r.get('upgrade_human_version') or r.get('latest_human_version')}"
    return text + (f". Cambios: {changes[:400]}" if changes else ". El catálogo no trae notas de cambios")


def _cpu_app(app: str) -> float:
    """CPU que usan ahora los contenedores de la app (ix-<app>-...)."""
    ok, text = _output(["docker", "stats", "--no-stream", "--format", "{{.Name}}\t{{.CPUPerc}}"], 30)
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
        return False, "Solo sé revisar apps de un TrueNAS (con midclt). " + error[:200]
    pending_items = [a for a in apps if a.get("upgrade_available")]
    if not pending_items:
        return True, f"Las {len(apps)} apps están al día."
    lines = [f"{a['name']} ({a.get('state', '?').lower()}): de {a.get('human_version', '?')} "
              f"{_summary_upgrade(a['name'])}" for a in pending_items]
    return True, f"{len(pending_items)} de {len(apps)} apps con versión nueva:\n" + "\n".join(lines)


def update_app(app: str, trial: bool) -> tuple[bool, str]:
    apps, error = _apps()
    if apps is None:
        return False, "Solo sé actualizar apps de un TrueNAS (con midclt). " + error[:200]
    data = next((a for a in apps if a.get("name") == app), None)
    if not data:
        return False, f"No existe la app {app}. Hay: {', '.join(a['name'] for a in apps)}"
    if not data.get("upgrade_available"):
        return False, f"{app} ya está al día ({data.get('human_version')})"
    before = data.get("human_version", "?")
    cpu = _cpu_app(app)
    in_usage = cpu >= CPU_IN_USAGE
    if trial:
        usage = f"Ahora ESTÁ EN USO (CPU {cpu} %): esperaría a que no se use" if in_usage else f"Ahora no está en uso (CPU {cpu} %)"
        return True, (f"Haría: actualizar {app} de {before} {_summary_upgrade(app)}. "
                      f"Antes, el TrueNAS hace snapshot de la app y de sus rutas. {usage}. "
                      f"Vuelta atrás: midclt call app.rollback {app} '{{\"app_version\": \"{data.get('version', '?')}\"}}'")
    if in_usage:
        return False, f"No actualizo {app}: está en uso (CPU {cpu} %). Pídemelo otra vez cuando no se use."
    changes = _summary_upgrade(app)  # se lee antes: después ya no hay «actualización»
    ok, text = _output(["midclt", "call", "-j", "app.upgrade", app,
                         json.dumps({"app_version": "latest", "snapshot_hostpaths": True})], WAIT_UPDATE)
    afterwards, _ = _apps()
    new = next((a for a in afterwards or [] if a.get("name") == app), {})
    if not ok:
        return False, f"La actualización de {app} falló: {text[-600:]}"
    return True, (f"{app} actualizada: de {before} a {new.get('human_version', '?')}; "
                  f"estado {str(new.get('state', '?')).lower()}. Pedido: {changes}. "
                  f"Vuelta atrás: app.rollback a la versión {data.get('version', '?')}.")


def do_task(cfg: dict, task: dict) -> tuple[bool, str]:
    """Hace (o prueba) una tarea de la lista blanca. Devuelve (ok, salida)."""
    action = task.get("action", "")
    params = task.get("params") if isinstance(task.get("params"), dict) else {}
    trial = bool(task.get("trial"))
    if action not in permitted(cfg):
        return False, f"Este equipo no permite «{action}» (ACCIONES={','.join(permitted(cfg))})"
    key = PARAMS.get(action)
    value = str(params.get(key, "")) if key else ""
    if key == "package" and not PACKAGE.match(value):
        return False, "Nombre de paquete no válido"
    if key in ("service", "container", "app") and not NAME.match(value):
        return False, f"Nombre de {key} no válido"
    if key == "host" and not HOST.match(value):
        return False, "Host no válido"
    if key == "command" and (not value or len(value) > 500 or "\n" in value):
        return False, "Orden no válida"
    if key == "system" and value not in SYSTEMS:
        return False, f"Sistema no válido (puede ser: {', '.join(SYSTEMS)})"
    if key == "mac":
        value = value.lower().replace("-", ":")
        if not MAC.match(value):
            return False, "MAC no válida"
    if action == "turn_on_machine":
        return wol(value, trial)
    if action in POWER:
        return power(cfg, action, value, trial)
    if action in ("open_url", "open_workshop", "open_chrome"):
        return open_web(cfg, action, value.strip(), trial)
    if action == "open_app":
        # APPS=nombre=ruta;nombre=ruta (igual que en Windows): solo se abren las de la lista
        mapping = dict(p.split("=", 1) for p in cfg.get("APPS", "").replace("\n", ";").split(";") if "=" in p)
        mapping = {k.strip().lower(): v.strip() for k, v in mapping.items()}
        path = mapping.get(value.lower())
        if not path:
            return False, f"«{value}» no está en la lista APPS de este equipo ({', '.join(mapping) or 'vacía'})"
        if trial:
            return True, f"Haría: abrir {path}"
        try:
            subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        except OSError as exc:
            return False, str(exc)
        return True, f"Abierto {value}"

    if action == "service_status":
        if not _exists_service(value):
            return False, f"No existe el servicio {value}" + _reason_service(value)
        ok, text = _output(["systemctl", "is-active", value], 10)
        if not text or "Failed" in text:
            text = _status_by_cgroup(value)
        return True, f"{value}: {text}"
    if action == "service_log":
        return _output(["journalctl", "-u", value, "-n", "30", "--no-pager", "-o", "short"])
    if action == "disk_space":
        portions = [f"{d['point']}: {d['free_gb']} GB libres de {d['total_gb']} ({d['usage_pct']} %)"
                  if "total_gb" in d else f"{d['point']}: {d['error']}" for d in measure_disks(listing(cfg.get("DISKS", "/")))]
        if cfg.get("ZFS") == "1":
            portions += [f"pool {p['name']}: {p['health']}, {p['usage_pct']} %" for p in measure_pools()]
        return True, "; ".join(portions)
    if action == "containers":
        return True, "; ".join(f"{c['name']}: {c['status']}" for c in measure_containers()) or "NoneOf"
    if action == "ping":
        return _output(["ping", "-c", "3", "-W", "2", value], 15)
    if action == "check_updates":
        return check_updates()
    if action == "update_app":
        return update_app(value, trial)
    if action in ("search_package", "install_package", "uninstall_package"):
        return packages(action, value, trial)
    if action == "catalog_apps":
        return catalog_apps(value)
    if action == "install_app":
        return install_app(value, trial)

    if action == "restart_service":
        if not _exists_service(value):
            return False, f"No existe el servicio {value}"
        if trial:
            _, now = _output(["systemctl", "is-active", value], 10)
            return True, f"Haría: systemctl restart {value}. Ahora está «{now}»"
        ok, text = _output(["systemctl", "restart", value], 60)
        _, now = _output(["systemctl", "is-active", value], 10)
        return ok, f"Reiniciado; ahora «{now}». {text}".strip()
    if action == "restart_container":
        status = _status_container(value)
        if status is None:
            return False, f"No existe el contenedor {value} (o no puedo consultar Docker)"
        if trial:
            return True, f"Haría: docker restart {value}. Ahora está «{status}»"
        ok, text = _output(["docker", "restart", value], 90)
        return ok, f"Reiniciado; ahora «{_status_container(value)}». {text if not ok else ''}".strip()
    if action == "terminal":
        if trial:
            return True, f"Haría en la terminal: {value}"
        # Orden libre: doblemente autorizada (TERMINAL=1 aquí y en el panel) y confirmada.
        try:
            r = subprocess.run(["/bin/sh", "-c", value], capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return False, "La orden tardó más de 60 s"
        return r.returncode == 0, ((r.stdout + r.stderr).strip() or f"código {r.returncode}")[-MAX_OUTPUT:]
    return False, f"Acción desconocida: {action}"


# ---------- paquetes del sistema (mini PCs y PC con Fedora) ----------
# Con PackageKit (pkcon): el agente sigue sin privilegios y polkit le deja instalar y
# quitar paquetes (regla de `admin/`, la pone `instalar.sh ... --admin`). Nunca en el
# TrueNAS: es un sistema cerrado; allí se instalan apps del catálogo (instalar_app).

def _is_truenas() -> bool:
    return os.path.exists("/usr/bin/midclt") or os.path.exists("/usr/local/bin/midclt")


def _status_package(package: str) -> tuple[bool | None, str]:
    """(instalado, detalle) sin privilegios. None si el paquete no existe."""
    ok, text = _output(["pkcon", "-p", "resolve", package], 60)
    if ok or "pkcon" not in text:
        lines = [l.strip() for l in text.splitlines() if l.strip().startswith(("Installed", "Available"))
                  and re.search(rf"\b{re.escape(package)}-\d", l)]
        if not lines:
            return None, "no existe en los repositorios"
        installed = any(l.startswith("Installed") for l in lines)
        return installed, re.sub(r"\s+", " ", lines[0])[:200]
    # Sin PackageKit: apt o dnf (solo para mirar).
    ok, text = _output(["apt-cache", "policy", package], 30)
    if ok and text:
        m = re.search(r"Installed: (\S+)", text) or re.search(r"Instalados: (\S+)", text)
        c = re.search(r"Candidate: (\S+)", text) or re.search(r"Candidato: (\S+)", text)
        if not c:
            return None, "no existe en los repositorios"
        installed = bool(m and m.group(1) not in ("(none)", "(ninguno)"))
        return installed, f"versión {c.group(1)}"
    ok, text = _output(["rpm", "-q", package], 15)
    if ok:
        return True, text.strip()
    ok, text = _output(["dnf", "-q", "info", package], 90)
    return (False, "available") if ok else (None, "no existe en los repositorios")


def packages(action: str, package: str, trial: bool) -> tuple[bool, str]:
    if _is_truenas():
        return False, ("El TrueNAS no admite paquetes del sistema (se perderían al actualizarlo). "
                       "Para programas, apps del catálogo: «instalar_app».")
    installed, detail = _status_package(package)
    if action == "search_package":
        if installed is None:
            return True, f"{package}: {detail}."
        return True, f"{package}: {'ya instalado' if installed else 'no instalado'} ({detail})."
    if installed is None:
        return False, f"{package}: {detail}."
    remove = action == "uninstall_package"
    if remove and not installed:
        return False, f"{package} no está instalado."
    if not remove and installed:
        return False, f"{package} ya está instalado ({detail})."
    has_pkcon = _output(["pkcon", "--version"], 10)[0]
    if trial:
        if not has_pkcon:
            return False, ("Falta PackageKit en este equipo para que pueda instalar sin ser root. "
                           "Una vez, en el equipo: sudo sh instalar.sh <equipo> \"<servicios>\" --admin")
        verb = "remove" if remove else "install"
        return True, (f"Haría: {verb} {package} ({detail}) con PackageKit. "
                      f"Para deshacerlo: {'install' if remove else 'uninstall'}_paquete {package}.")
    command = ["pkcon", "-y", "-p", "remove" if remove else "install", package]
    ok, text = _output(command, WAIT_PACKAGES)
    now, _ = _status_package(package)
    if not ok or now == remove:
        if "Not authorized" in text or "not authorized" in text:
            return False, "polkit no me deja: falta la regla de admin (sudo sh instalar.sh <equipo> \"<servicios>\" --admin)."
        return False, f"No ha salido bien: {text[-600:]}"
    if remove:
        return True, f"{package} quitado. Para volver a ponerlo: instalar_paquete {package}."
    return True, f"{package} instalado. Para quitarlo: desinstalar_paquete {package}."


# ---------- apps del catálogo del TrueNAS ----------

def catalog_apps(looks_up: str) -> tuple[bool, str]:
    available, error = _midclt("app.available", "[]", json.dumps({"limit": 2000}), wait=120)
    if available is None:
        return False, "Solo sé mirar el catálogo de un TrueNAS (con midclt). " + error[:200]
    b = looks_up.lower()
    found = [a for a in available if b in str(a.get("name", "")).lower() or b in str(a.get("title", "")).lower()]
    if not found:
        return True, f"Nada en el catálogo con «{looks_up}»."
    installed = {a.get("name") for a in (_apps()[0] or [])}
    lines = [f"{a.get('name')} ({a.get('train', '?')}, {a.get('latest_app_version') or a.get('latest_version', '?')})"
              + (" · ya instalada" if a.get("name") in installed else "") for a in found[:10]]
    return True, f"{len(found)} en el catálogo:\n" + "\n".join(lines)


def _pool_apps() -> str | None:
    cfg, _ = _midclt("docker.config")
    return cfg.get("pool") if isinstance(cfg, dict) and cfg.get("pool") else None


def install_app(app: str, trial: bool) -> tuple[bool, str]:
    available, error = _midclt("app.available", json.dumps([["name", "=", app]]), wait=120)
    if available is None:
        return False, "Solo sé instalar apps en un TrueNAS (con midclt). " + error[:200]
    if not available:
        return False, f"No hay ninguna app «{app}» en el catálogo. Busca antes con catalogo_apps."
    sheet = available[0]
    gear_train = sheet.get("train") or "stable"
    if app in {a.get("name") for a in (_apps()[0] or [])}:
        return False, f"{app} ya está instalada."
    pool = _pool_apps()
    if not pool:
        return False, "No sé en qué pool están las apps (docker.config sin pool)."
    name_snap = f"white-before-install-{app}-{time.strftime('%Y%m%d-%H%M%S')}"
    if trial:
        return True, (f"Haría: snapshot {pool}/ix-apps@{name_snap} y luego instalar {app} ({gear_train}, "
                      f"{sheet.get('latest_app_version') or sheet.get('latest_version', '?')}) con sus valores por defecto. "
                      f"Si la app pide datos obligatorios (rutas, contraseñas), paro y te digo cuáles. "
                      f"Para deshacerlo: midclt call -j app.delete {app}.")
    _, error = _midclt("zfs.snapshot.create", json.dumps({"dataset": f"{pool}/ix-apps", "name": name_snap,
                                                           "recursive": True}))
    if error:
        return False, f"No hago nada: no he podido hacer el snapshot previo ({error[:200]})."
    ok, text = _output(["midclt", "call", "-j", "app.create",
                         json.dumps({"app_name": app, "catalog_app": app, "train": gear_train, "values": {}})], WAIT_PACKAGES)
    if not ok:
        return False, (f"No se ha instalado {app} (snapshot {name_snap} hecho, nada cambiado): {text[-500:]}. "
                       "Seguramente pide datos obligatorios: hay que instalarla desde la web del TrueNAS.")
    return True, f"{app} instalada. Snapshot previo: {pool}/ix-apps@{name_snap}. Para quitarla: app.delete {app}."


# ---------- energía (fase 4) ----------

_COMMAND_POWER = {"turn_off_machine": ("poweroff", "turn_off"), "restart_machine": ("reboot", "restart"),
                  "suspend_machine": ("suspend", "suspender"), "change_system": ("reboot", "restart")}
UNIT_BOOT = "white-choose-boot@{}.service"


def _sessions() -> str:
    """Quién tiene sesión abierta (para avisar en la prueba). Funciona sin privilegios."""
    ok, text = _output(["loginctl", "list-sessions", "--no-legend"], 10)
    if not ok:
        return "no sé si hay sesiones abiertas"
    users = sorted({p[2] for p in (l.split() for l in text.splitlines()) if len(p) >= 3})
    return f"sesiones abiertas de: {', '.join(users)}" if users else "nadie con sesión abierta"


def _deferred(command: list[str], wait: float) -> None:
    """Lanza la orden dentro de `espera` s, para que antes salga el resultado al cerebro."""
    t = threading.Timer(wait, lambda: subprocess.run(command, capture_output=True, timeout=60))
    t.daemon = False
    t.start()


def wol(mac: str, trial: bool) -> tuple[bool, str]:
    """Wake-on-LAN: paquete mágico (6×FF + 16×MAC) por difusión UDP al puerto 9."""
    if trial:
        return True, f"Haría: enviar el paquete mágico a {mac} por difusión (UDP 9)"
    package = b"\xff" * 6 + bytes.fromhex(mac.replace(":", "")) * 16
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.sendto(package, ("255.255.255.255", 9))
    return True, f"Paquete mágico enviado a {mac}"


def power(cfg: dict, action: str, system_target: str, trial: bool) -> tuple[bool, str]:
    verb_systemd, verb = _COMMAND_POWER[action]
    wait = float(cfg.get("WAIT_POWER") or WAIT_POWER)
    unit = UNIT_BOOT.format(system_target) if action == "change_system" else ""
    if trial:
        portions = [f"Haría: {verb} el equipo dentro de {wait:g} s"
                  + (f", eligiendo {system_target} para el siguiente arranque ({unit})" if unit else ""),
                  _sessions()]
        if unit and not os.path.exists("/etc/systemd/system/white-choose-boot@.service"):
            return False, "Falta instalar la parte del PC: sudo sh instalar.sh PC \"...\" --pc"
        return True, ". ".join(portions)
    if unit:
        ok, text = _output(["systemctl", "start", unit], 30)
        if not ok:
            return False, f"No he podido elegir {system_target} para el siguiente arranque: {text}"
    _deferred(["systemctl", verb_systemd], wait)
    extra = f" en {system_target}" if unit else ""
    return True, f"Voy a {verb} el equipo{extra} dentro de {wait:g} s."


def sign(token: str, stamp: str, method: str, path: str, body: bytes) -> str:
    """HMAC-SHA256 de la petición; misma fórmula que brain/white/firma.py."""
    key = hashlib.sha256(token.encode()).hexdigest().encode()
    message = f"{stamp}\n{method.upper()} {path}\n".encode() + (body or b"")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def _request(cfg: dict, path: str, body: dict | None = None, wait: int = 15) -> dict:
    url = cfg.get("WHITE_URL", "http://192.168.1.10:8700").rstrip("/") + path
    data = json.dumps(body).encode() if body is not None else None
    method = "POST" if data is not None else "GET"
    stamp = str(int(time.time()))
    path_signed = urllib.parse.urlsplit(url).path
    request = urllib.request.Request(url, data=data, method=method, headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cfg['AGENT_TOKEN']}",
        "X-Stamp": stamp,
        "X-Signature": sign(cfg["AGENT_TOKEN"], stamp, method, path_signed, data or b""),
    })
    with urllib.request.urlopen(request, timeout=wait) as r:
        return json.loads(r.read())


def attend(cfg: dict, tasks: list) -> None:
    """Hace cada tarea y devuelve su resultado al cerebro."""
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


def poll(cfg: dict, wait: int = 0) -> tuple[bool, bool]:
    """Pregunta por tareas y las atiende (con «espera», el cerebro retiene la petición hasta que haya una).
    Devuelve (False si el cerebro no le da tareas (token común), si había tareas)."""
    try:
        path = "/api/agents/tasks" + (f"?wait={int(wait)}" if wait else "")
        tasks = _request(cfg, path, wait=15 + int(wait)).get("tasks")
        attend(cfg, tasks)
        return True, bool(tasks)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return False, False
    except (urllib.error.URLError, OSError, ValueError):
        pass
    return True, False


def wait_for_tasks(cfg: dict, seconds: float, poll_every: float) -> None:
    """Durante «segundos», atento a tareas: poll_every largo (llegan en <1 s); si el cerebro no lo
    admite y contesta al momento, vuelve a preguntar cada «poll_every» segundos."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        t0 = time.monotonic()
        follow, had = poll(cfg, int(min(20, max(0, end - t0 - 1))))
        if not follow:
            time.sleep(max(0.0, end - time.monotonic()))
            return
        if not had and time.monotonic() - t0 < 2:
            time.sleep(max(1.0, min(poll_every, end - time.monotonic())))


# ---------- envío ----------

def send(cfg: dict, inf: dict) -> dict:
    """Manda el informe y quién es el agente. La respuesta trae sus tareas, si tiene."""
    return _request(cfg, "/api/agents/report",
                     {"machine": cfg["MACHINE"], "report": inf, "log": data_log(cfg)})


def main() -> int:
    ap = argparse.ArgumentParser(description="Agente de estado de White")
    ap.add_argument("--config", required=True, help="fichero KEY=valor")
    ap.add_argument("--one-time", action="store_true", help="enviar un informe y salir (cron)")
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

    interval = max(30, int(cfg.get("INTERVAL", "60")))
    cfg["_loop"] = not args.once
    poll_every = max(5, int(cfg.get("POLL", "15")))
    while True:
        try:
            r = send(cfg, report(cfg))
            if r.get("alerts"):
                print("Alerts:", "; ".join(a["message"] for a in r["alerts"]))
            attend(cfg, r.get("tasks"))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            # Sin cerebro no pasa nada: se reintenta en la siguiente vuelta.
            print(f"No he podido enviar el informe: {exc}", file=sys.stderr)
            if args.once:
                return 1
        if args.once:
            # Con cron: sigue atento a tareas un rato (menos que el intervalo del cron).
            wait_for_tasks(cfg, min(110, int(cfg.get("WAIT_TASKS", "0"))), poll_every)
            return 0
        if cfg.get("TASKS") == "1":
            wait_for_tasks(cfg, interval, poll_every)
        else:
            time.sleep(interval)


if __name__ == "__main__":
    sys.exit(main())
