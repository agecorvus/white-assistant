"""Turn off, restart, suspend, choose the next system to boot and wake other machines up."""

from __future__ import annotations

import os
import socket
import subprocess
import threading

from . import shell

WAIT_POWER = 10     # s between answering the brain and turning off/restarting
_COMMAND_POWER = {"turn_off_machine": ("poweroff", "turn off"), "restart_machine": ("reboot", "restart"),
                  "suspend_machine": ("suspend", "suspend"), "change_system": ("reboot", "restart")}
UNIT_BOOT = "white-choose-boot@{}.service"


def _sessions() -> str:
    """Who has an open session (to warn in the dry run). Works without privileges."""
    ok, text = shell.output(["loginctl", "list-sessions", "--no-legend"], 10)
    if not ok:
        return "I don't know whether there are open sessions"
    users = sorted({p[2] for p in (l.split() for l in text.splitlines()) if len(p) >= 3})
    return f"open sessions of: {', '.join(users)}" if users else "nobody is logged in"


def _deferred(command: list[str], wait: float) -> None:
    """Launches the command after `wait` s, so that the result reaches the brain first."""
    t = threading.Timer(wait, lambda: subprocess.run(command, capture_output=True, timeout=60))
    t.daemon = False
    t.start()


def wol(mac: str, trial: bool) -> tuple[bool, str]:
    """Wake-on-LAN: magic packet (6xFF + 16xMAC) by UDP broadcast to port 9."""
    if trial:
        return True, f"I would do: broadcast the magic packet to {mac} (UDP 9)"
    package = b"\xff" * 6 + bytes.fromhex(mac.replace(":", "")) * 16
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.sendto(package, ("255.255.255.255", 9))
    return True, f"Magic packet sent to {mac}"


def power(cfg: dict, action: str, system_target: str, trial: bool) -> tuple[bool, str]:
    verb_systemd, verb = _COMMAND_POWER[action]
    wait = float(cfg.get("WAIT_POWER") or WAIT_POWER)
    unit = UNIT_BOOT.format(system_target) if action == "change_system" else ""
    if trial:
        portions = [f"I would do: {verb} the machine in {wait:g} s"
                  + (f", choosing {system_target} for the next boot ({unit})" if unit else ""),
                  _sessions()]
        if unit and not os.path.exists("/etc/systemd/system/white-choose-boot@.service"):
            return False, "The PC part is not installed: sudo sh install.sh PC \"...\" --pc"
        return True, ". ".join(portions)
    if unit:
        ok, text = shell.output(["systemctl", "start", unit], 30)
        if not ok:
            return False, f"I couldn't choose {system_target} for the next boot: {text}"
    _deferred(["systemctl", verb_systemd], wait)
    extra = f" into {system_target}" if unit else ""
    return True, f"Going to {verb} the machine{extra} in {wait:g} s."
