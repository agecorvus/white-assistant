"""The closed list of actions, which ones this machine accepts and how their parameters are checked."""

from __future__ import annotations

import re
import sys

from . import VERSION
from .config import listing

# Same list as in the brain (brain/white/fleet.py). Whatever is not here AND in ACTIONS= of the
# configuration file is not done.
READING = ("service_status", "service_log", "disk_space", "containers", "ping",
           "check_updates", "search_package", "catalog_apps")
POWER = ("turn_off_machine", "restart_machine", "suspend_machine", "change_system")
CHANGE = ("restart_service", "restart_container", "update_app",
           "install_package", "uninstall_package", "install_app", "turn_on_machine",
           "open_app", "open_url", "open_workshop", "open_chrome") + POWER
ALL_OF = READING + CHANGE + ("terminal",)
SYSTEMS = ("windows", "fedora")
PARAMS = {"service_status": "service", "service_log": "service", "ping": "host",
          "restart_service": "service", "restart_container": "container", "update_app": "app",
          "terminal": "command", "change_system": "system",
          "search_package": "package", "install_package": "package", "uninstall_package": "package",
                   "catalog_apps": "app", "install_app": "app", "turn_on_machine": "mac",
                   "open_url": "url", "open_chrome": "url", "open_app": "app"}
MAC = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")
PACKAGE = re.compile(r"^[a-z0-9][a-z0-9+._-]{0,80}$")
NAME = re.compile(r"^[A-Za-z0-9@._:-]{1,80}$")
HOST = re.compile(r"^[A-Za-z0-9.-]{1,80}$")


def permitted(cfg: dict) -> list[str]:
    """Actions this machine accepts. By default, only the read-only ones."""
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
