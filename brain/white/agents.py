"""Reports from the status agents.

Each machine runs a small agent that every few minutes sends CPU, RAM,
temperature, disks, services and containers to POST /api/agents/report. Only the
latest report of each machine is stored here, and the alerts are worked out (full
disk, high temperature, service down...). They show in the panel and, if there is
a bot, in Telegram.

Agents use their own token (AGENT_TOKEN), different from the panel's: whoever
steals it can only send reports, not give orders.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .db import BaseData

# Alert thresholds. Simple on purpose; tune them with use.
DISK_ALERT = 85.0       # % used
DISK_SEVERE = 95.0
RAM_ALERT = 92.0         # % of RAM used (cache not included)
TEMP_ALERT = 75.0        # °C
TEMP_SEVERE = 85.0
TEMP_DISK_ALERT = 55.0  # °C, hard disks and NVMe
LOADING_ALERT = 2.0        # 1-minute load per core
MINUTES_WITHOUT_NEWS = 10  # an alert is raised if an agent is silent for longer than this
PULSES_FOR_RED = 3  # missed heartbeats in a row before marking "no connection"
EXTRA_OLD_S = 3600      # another program's JSON untouched for an hour (unless it says "each_s")

STATES_SERVICE_OK = {"active", "running", "healthy", "ok", "online"}
HEALTH_POOL_OK = {"ONLINE"}

# Report limit, so a broken agent does not fill the database.
SIZE_MAXIMUM = 64_000


class ErrorReport(ValueError):
    """Report in a format that is not understood."""


def _num(value, default=None):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _dic(value) -> dict:
    return value if isinstance(value, dict) else {}


def _listing(value) -> list[dict]:
    """Only the elements that are dictionaries: a broken agent takes nothing down."""
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def compute_alerts(inf: dict) -> list[dict]:
    """Returns [{level: warning|error, message}] from a report."""
    alerts = []

    def add(level, message):
        alerts.append({"level": level, "message": message})

    for d in _listing(inf.get("disks")):
        pct = _num(d.get("usage_pct"))
        if pct is None:
            continue
        if pct >= DISK_SEVERE:
            add("error", f"Disk {d.get('point', '?')} at {pct:.0f}%")
        elif pct >= DISK_ALERT:
            add("alert", f"Disk {d.get('point', '?')} at {pct:.0f}%")

    ram = _num(_dic(inf.get("ram")).get("usage_pct"))
    if ram is not None and ram >= RAM_ALERT:
        add("alert", f"RAM at {ram:.0f}%")

    temp = _num(inf.get("temperature_c"))
    if temp is not None:
        if temp >= TEMP_SEVERE:
            add("error", f"Very high temperature: {temp:.0f} °C")
        elif temp >= TEMP_ALERT:
            add("alert", f"High temperature: {temp:.0f} °C")

    temp_disks = _num(inf.get("temperature_disks_c"))
    if temp_disks is not None and temp_disks >= TEMP_DISK_ALERT:
        add("alert", f"Hot disks: {temp_disks:.0f} °C")

    cpu = _dic(inf.get("cpu"))
    loading, cores = _num(cpu.get("loading_1m")), _num(cpu.get("cores"), 1) or 1
    if loading is not None and loading / cores >= LOADING_ALERT:
        add("alert", f"High load: {loading:.1f} with {cores:.0f} cores")

    for s in _listing(inf.get("services")):
        status_s = str(s.get("status", "")).lower()
        if status_s not in STATES_SERVICE_OK:
            # "unknown" = the agent could not ask systemd: the service is not necessarily down, so
            # it is only a warning (not urgent, does not buzz the phone). "inactive" is not an
            # outage either: one-shot services with a timer (my-timer...) almost always are.
            level = "alert" if status_s in ("unknown", "", "inactive") else "error"
            add(level, f"Service {s.get('name', '?')}: {s.get('status', 'unknown')}")

    for c in _listing(inf.get("containers")):
        status = str(c.get("status", "")).lower()
        # "Exited (0)" is normal (start-up containers that already finished well).
        with_error = status.startswith("exited") and not status.startswith("exited (0)")
        if "unhealthy" in status or "restarting" in status or with_error:
            add("error", f"Container {c.get('name', '?')}: {c.get('status')}")

    for p in _listing(inf.get("pools")):
        if str(p.get("health", "")).upper() not in HEALTH_POOL_OK:
            add("error", f"Pool ZFS {p.get('name', '?')}: {p.get('health')}")
        pct = _num(p.get("usage_pct"))
        if pct is not None and pct >= DISK_ALERT:
            add("alert" if pct < DISK_SEVERE else "error", f"Pool {p.get('name', '?')} at {pct:.0f}%")

    for e in _listing(inf.get("extra")):
        # Reports from other programs (bots, scripts...): "status" is enough.
        name = e.get("name", "extra")
        if str(e.get("status", "ok")).lower() not in STATES_SERVICE_OK:
            add("alert", f"{name}: {e.get('status')}")
        errors = e.get("errors")
        if isinstance(errors, list) and errors:
            last = errors[-1]
            text = last.get("message", "") if isinstance(last, dict) else str(last)
            add("alert", f"{name}: {len(errors)} error(s); latest: {text[:120]}")
        # A program that stops writing its JSON has hung.
        age, each = _num(e.get("age_s")), _num(e.get("each_s"))
        limit = 3 * each if each else EXTRA_OLD_S
        if age is not None and age > limit:
            add("alert", f"{name}: not updated for {age / 60:.0f} min")
    return alerts


class ReportsAgents:
    def __init__(self, db: BaseData, zone: str, clock=None, devices=None):
        self.db = db
        self.zone = ZoneInfo(zone)
        self.clock = clock or (lambda: datetime.now(self.zone))
        self.devices = devices   # devices.Devices (ARP table) or None

    def save(self, machine: str, report: dict) -> list[dict]:
        """Stores the report (replaces the previous one) and returns its alerts."""
        machine = (machine or "").strip()
        if not machine or len(machine) > 40:
            raise ErrorReport("The machine name is missing or too long")
        text = json.dumps(report, ensure_ascii=False)
        if len(text) > SIZE_MAXIMUM:
            raise ErrorReport("Report too large")
        alerts = compute_alerts(report)
        now = self.clock().isoformat(timespec="seconds")
        with self.db.cursor() as cur:
            cur.execute(
                "INSERT INTO reports_agents (machine, ts, data, alerts) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(machine) DO UPDATE SET ts=excluded.ts, data=excluded.data, alerts=excluded.alerts",
                (machine, now, text, json.dumps(alerts, ensure_ascii=False)),
            )
        if self.devices and "neighbors" in report:
            self.devices.update(machine, report["neighbors"])
        return alerts

    def all_of(self) -> dict[str, dict]:
        """Latest report of each machine, with its alerts and whether it is up to date."""
        limit = self.clock() - timedelta(minutes=MINUTES_WITHOUT_NEWS)
        with self.db.cursor() as cur:
            rows = cur.execute("SELECT machine, ts, data, alerts FROM reports_agents").fetchall()
        res = {}
        now = self.clock()
        for f in rows:
            ts = datetime.fromisoformat(f["ts"])
            data = json.loads(f["data"])
            alerts = json.loads(f["alerts"])
            # With an interval declared by the agent: "no connection" after 3 missed heartbeats.
            # Without it, the old 10-minute rule applies.
            interval = data.get("interval_s")
            if isinstance(interval, (int, float)) and not isinstance(interval, bool):
                interval = min(max(float(interval), 30.0), 600.0)
                lost = int(max(0.0, (now - ts).total_seconds()) // interval)
                up_to_date = lost < PULSES_FOR_RED
            else:
                up_to_date = ts >= limit
                lost = 0 if up_to_date else PULSES_FOR_RED
            if not up_to_date:
                alerts = [{"level": "alert", "priority": "important", "message": f"No news from the agent since {f['ts'][11:16]}"}]
                status = "red"
            elif lost or alerts:
                status = "amber"
            else:
                status = "green"
            res[f["machine"]] = {"ts": f["ts"], "up_to_date": up_to_date, "status": status, "pulses_lost": lost,
                                "report": data, "alerts": alerts}
        return res

    def alerts(self) -> list[dict]:
        """Flat list of alerts from all machines (for the panel)."""
        listing = [{"machine": eq, **a} for eq, d in sorted(self.all_of().items()) for a in d["alerts"]]
        if self.devices:
            listing += self.devices.alerts()
        return listing


def summary_short(report: dict) -> dict:
    """The figures that fit on a panel card."""
    disks = [_num(d.get("usage_pct")) for d in _listing(report.get("disks"))]
    disks += [_num(p.get("usage_pct")) for p in _listing(report.get("pools"))]
    disks = [d for d in disks if d is not None]
    return {
        "cpu_pct": _num(_dic(report.get("cpu")).get("usage_pct")),
        "ram_pct": _num(_dic(report.get("ram")).get("usage_pct")),
        "temp_c": _num(report.get("temperature_c")),
        "disk_max_pct": max(disks) if disks else None,
    }
