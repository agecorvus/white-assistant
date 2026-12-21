"""Measurements: CPU, RAM, temperatures, disks, services, containers, pools and network neighbours."""

from __future__ import annotations

import glob
import json
import os
import shutil
import socket
import time

from . import VERSION, shell
from .config import listing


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
    # On TrueNAS the ZFS cache (ARC) counts as used but frees itself.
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


# Reliable sensors by kind. Others (e.g. "gigabyte_wmi") give nonsense readings on some boards, so
# they are ignored.
SENSORS_CPU = {"coretemp", "k10temp", "zenpower", "cpu_thermal", "x86_pkg_temp"}
SENSORS_DISK = {"drivetemp", "nvme"}


def read_sensors() -> list[tuple[str, float]]:
    """(kind of sensor, °C) from hwmon and the thermal zones."""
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
    """(CPU, disks): the highest of each group. Without a CPU sensor, uses ACPI."""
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
            disks.append({"point": point, "error": "does not exist"})
            continue
        disks.append({
            "point": point,
            "total_gb": round(u.total / 1e9, 1),
            "free_gb": round(u.free / 1e9, 1),
            "usage_pct": round(100 * u.used / u.total, 1) if u.total else 0,
        })
    return disks


FOLDERS_UNITS = ("/etc/systemd/system", "/run/systemd/system", "/lib/systemd/system", "/usr/lib/systemd/system")


def _status_by_cgroup(name: str) -> str:
    """Without talking to systemd (the agent's sandbox keeps systemctl from connecting): "active" if the
    service has processes in its cgroup, "inactive" if its unit exists and has none, and
    "unknown" if it is not a system service (for example, a user one)."""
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
        output = (shell.run(["systemctl", "is-active", n]) or "").strip()
        res.append({"name": n, "status": output or _status_by_cgroup(n)})
    return res


def measure_containers() -> list[dict]:
    output = shell.run(["docker", "ps", "-a", "--format", "{{.Names}}\t{{.Status}}"])
    if output is None:
        return [{"name": "docker", "status": "I can't query it"}]
    res = []
    for line in output.splitlines():
        name, _, status = line.partition("\t")
        res.append({"name": name, "status": status})
    return res


def measure_pools() -> list[dict]:
    output = shell.run(["zpool", "list", "-H", "-p", "-o", "name,health,size,alloc"])
    if output is None:
        return []
    res = []
    for line in output.splitlines():
        name, health, size, used = line.split("\t")
        size, used = int(size), int(used)
        res.append({"name": name, "health": health, "total_gb": round(size / 1e9, 1),
                    "usage_pct": round(100 * used / size, 1) if size else 0})
    return res


def read_extra(directory: str) -> list[dict]:
    """JSON left by other programs (e.g. trading bots)."""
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
            res.append({"name": os.path.basename(path), "status": "unreadable JSON"})
    return res


def read_arp(path: str = "/proc/net/arp", maximum: int = 256) -> list[dict]:
    """Network neighbours the system already knows (IP and MAC). Passive: it sends nothing.

    Format of /proc/net/arp:
      IP address  HW type  Flags  HW address  Mask  Device
    Flags 0x2 = complete entry; incomplete ones (0x0) have no useful MAC.
    """
    neighbors = []
    try:
        with open(path, encoding="ascii", errors="replace") as f:
            next(f, None)  # header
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
    if cfg.get("_loop"):  # in loop mode the brain knows how often I report and notices missed beats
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
