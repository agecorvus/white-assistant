"""Watchdog alerts in the brain (robustness)."""

import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from white.watchdog import alerts

NOW = datetime(2026, 12, 5, 20, 0, tzinfo=ZoneInfo("Europe/Madrid"))


def write(tmp_path, **data):
    path = tmp_path / "watchdog.json"
    path.write_text(json.dumps({"checked": NOW.isoformat(), **data}))
    return path


def test_without_file_does_not_have_alerts(tmp_path):
    assert alerts(tmp_path / "no.json", NOW) == []


def test_service_down_is_urgent(tmp_path):
    r = write(tmp_path, services={"query": {"ok": False, "since": "2026-12-05T19:40:00+01:00",
                                                   "error": "ConnectionRefusedError"}})
    a = alerts(r, NOW)
    assert a[0]["priority"] == "urgent" and "the query panel has not answered since 19:40" in a[0]["message"]


def test_down_sweep_and_restart(tmp_path):
    r = write(tmp_path, services={"brain": {"ok": True}},
                 outages=[{"service": "brain", "since": "2026-12-05T03:10:00+01:00", "until": "2026-12-05T03:25:00+01:00"},
                         {"service": "brain", "since": "2026-12-01T03:10:00+01:00", "until": "2026-12-01T03:25:00+01:00"}],
                 restarts=[{"ts": "2026-12-05T19:30:00+01:00", "service": "brain", "ok": True}])
    texts = [x["message"] for x in alerts(r, NOW)]
    assert "White's brain was down from 03:10 to 03:25" in texts
    assert len([t for t in texts if "was down" in t]) == 1   # the one from 4 days ago is gone
    assert any("restarted the brain at 19:30" in t for t in texts)


def test_watchdog_stopped(tmp_path):
    r = write(tmp_path, services={})
    a = alerts(r, NOW + timedelta(minutes=30))
    assert a[0]["priority"] == "important" and "has not checked" in a[0]["message"]
