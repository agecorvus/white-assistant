"""Devices on the home network: who is connected and who is new.

Reading the device list from the router needs its credentials, so this is done
**passively**: each agent with `ARP=1` sends the ARP table of its machine in its
report (`/proc/net/arp`: the IPs and MACs it has talked to recently). The network
is not scanned and nothing is sent: it only reads what the system already knows.

How it decides what is "unknown":
1. Only IPs of the home network count (`LAN_NETWORK`, 192.168.1.0/24 by default).
   Docker's internal networks are ignored.
2. **Learning:** during the first `HOURS_LEARNING` since the first data, everything
   that appears goes into the initial inventory without an alert.
3. After that, each new MAC is an **important alert** ("Unknown device...") until
   the user says what it is ("the device 192.168.1.50 is Ana's phone"). Whatever
   is in the initial inventory stays "not reviewed", without an alert.
4. The IPs in `MACHINES` are recognised on their own, with their name.

A device is never deleted: a phone that leaves and returns is the same one.
"""

from __future__ import annotations

import ipaddress
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .db import BaseData

HOURS_LEARNING = 24
HOURS_RECENT = 24          # an unknown device alerts as long as it was seen within this time
MAX_NEIGHBORS = 256            # per report
_MAC = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")
_MAC_EMPTY = "00:00:00:00:00:00"


class ErrorDevice(ValueError):
    """Device that does not exist, or invalid name."""


def mac_random(mac: str) -> bool:
    """"Locally administered" MAC: phones use them to avoid being tracked."""
    try:
        return bool(int(mac[1], 16) & 0b0010)
    except (ValueError, IndexError):
        return False


def read_networks(text: str) -> list[ipaddress.IPv4Network]:
    """"192.168.1.0/24,10.0.0.0/24" -> networks. Empty -> 192.168.1.0/24."""
    networks = []
    for chunk in filter(None, (t.strip() for t in (text or "192.168.1.0/24").split(","))):
        networks.append(ipaddress.ip_network(chunk, strict=False))
    return networks


class Devices:
    def __init__(self, db: BaseData, zone: str, networks: str = "", machines: dict | None = None, clock=None):
        self.db = db
        self.zone = ZoneInfo(zone)
        self.networks = read_networks(networks)
        # IP -> name of the known machines (MACHINES in .env).
        self.machines = {ip: name for name, (ip, *_rest) in (machines or {}).items()}
        self.clock = clock or (lambda: datetime.now(self.zone))

    def _now(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    def _in_lan(self, ip: str) -> bool:
        try:
            return any(ipaddress.ip_address(ip) in r for r in self.networks)
        except ValueError:
            return False

    def _start(self, cur) -> str:
        """Date of the first ARP data (learning starts). Stored the first time."""
        f = cur.execute("SELECT value FROM settings WHERE key = 'devices_since'").fetchone()
        if f and f["value"]:
            return f["value"]
        now = self._now()
        cur.execute("INSERT INTO settings (key, value) VALUES ('devices_since', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (now,))
        return now

    def training(self) -> tuple[bool, str | None]:
        """(still learning?, time it ends)."""
        with self.db.cursor() as cur:
            f = cur.execute("SELECT value FROM settings WHERE key = 'devices_since'").fetchone()
        if not f or not f["value"]:
            return True, None
        end = datetime.fromisoformat(f["value"]) + timedelta(hours=HOURS_LEARNING)
        return self.clock() < end, end.isoformat(timespec="seconds")

    # ---------- input: an agent's ARP table ----------

    def update(self, machine: str, neighbors) -> int:
        """Stores the neighbours sent by an agent. Returns how many are new."""
        if not isinstance(neighbors, list):
            return 0
        clean_ones = {}
        for v in neighbors[:MAX_NEIGHBORS]:
            if not isinstance(v, dict):
                continue
            ip, mac = str(v.get("ip", "")).strip(), str(v.get("mac", "")).strip().lower()
            if _MAC.match(mac) and mac != _MAC_EMPTY and self._in_lan(ip):
                clean_ones[mac] = ip
        if not clean_ones:
            return 0
        now = self._now()
        new_items = 0
        with self.db.cursor() as cur:
            start = self._start(cur)
            in_learning = now < (datetime.fromisoformat(start)
                                      + timedelta(hours=HOURS_LEARNING)).isoformat(timespec="seconds")
            for mac, ip in clean_ones.items():
                exists = cur.execute("SELECT mac FROM devices WHERE mac = ?", (mac,)).fetchone()
                if exists:
                    cur.execute("UPDATE devices SET ip = ?, last = ?, seen_by = ? WHERE mac = ?",
                                (ip, now, machine, mac))
                    continue
                name = self.machines.get(ip, "")
                cur.execute(
                    "INSERT INTO devices (mac, ip, name, known, initial, first, last, seen_by) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (mac, ip, name, 1 if name else 0, 1 if in_learning else 0, now, now, machine))
                new_items += 1
        return new_items

    # ---------- query ----------

    @staticmethod
    def _status(f) -> str:
        if f["known"]:
            return "known"
        return "not reviewed" if f["initial"] else "unknown"

    def listing(self) -> list[dict]:
        """All of them, unknown ones first and then by IP."""
        with self.db.cursor() as cur:
            rows = cur.execute("SELECT * FROM devices").fetchall()
        res = [{
            "mac": f["mac"], "ip": f["ip"], "name": f["name"], "status": self._status(f),
            "random": mac_random(f["mac"]), "first": f["first"], "last": f["last"],
            "seen_by": f["seen_by"],
        } for f in rows]
        command = {"unknown": 0, "not reviewed": 1, "known": 2}

        def key_ip(d):
            try:
                return int(ipaddress.ip_address(d["ip"]))
            except ValueError:
                return 0
        return sorted(res, key=lambda d: (command[d["status"]], key_ip(d)))

    def search(self, who: str) -> dict:
        """By MAC, IP or name (case-insensitive). Error if there is none or several."""
        who = (who or "").strip().lower()
        if not who:
            raise ErrorDevice("Tell me the IP, the MAC or the name of the device")
        all_of = self.listing()
        for field in ("mac", "ip"):
            for d in all_of:
                if d[field] == who:
                    return d
        by_name = [d for d in all_of if d["name"] and d["name"].lower() == who]
        if len(by_name) == 1:
            return by_name[0]
        raise ErrorDevice(f"I don't know any device \"{who}\". Look at the list with \"network devices\".")

    def know(self, who: str, name: str) -> dict:
        """Marks a device as known and names it."""
        name = (name or "").strip()
        if not name or len(name) > 60:
            raise ErrorDevice("Give it a name of 1 to 60 characters")
        d = self.search(who)
        with self.db.cursor() as cur:
            cur.execute("UPDATE devices SET name = ?, known = 1 WHERE mac = ?", (name, d["mac"]))
        return {**d, "name": name, "status": "known"}

    def restore(self, mac: str, name: str, known: bool) -> None:
        """Undoes "get to know": leaves the name and the mark as they were."""
        with self.db.cursor() as cur:
            cur.execute("UPDATE devices SET name = ?, known = ? WHERE mac = ?",
                        (name or "", int(known), mac))

    def alerts(self) -> list[dict]:
        """One important alert per unknown device seen in the last 24 h."""
        since = (self.clock() - timedelta(hours=HOURS_RECENT)).isoformat(timespec="seconds")
        res = []
        for d in self.listing():
            if d["status"] != "unknown" or d["last"] < since:
                continue
            extra = ", random MAC (probably a phone or a tablet)" if d["random"] else ""
            # The MAC goes in "machine": that way each device is a different alert (see alerts.key).
            res.append({"machine": f"network · {d['mac']}", "level": "alert", "priority": "important",
                        "message": f"Unknown device on the network: {d['ip']}{extra}. "
                                   "Tell me what it is to stop the alert"})
        return res
