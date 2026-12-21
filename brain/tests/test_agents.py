"""Reports from the status agents (phase 2)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from white.agents import ReportsAgents, compute_alerts, summary_short
from white.main import create_app

from .conftest import TOKEN, ClockFixed, do_config

TOKEN_AGENT = "a" * 40
PANEL = {"Authorization": f"Bearer {TOKEN}"}
AGENT = {"Authorization": f"Bearer {TOKEN_AGENT}"}

HEALTHY = {
    "cpu": {"usage_pct": 5, "loading_1m": 0.3, "cores": 2},
    "ram": {"usage_pct": 40},
    "temperature_c": 45,
    "disks": [{"point": "/", "usage_pct": 30}],
    "services": [{"name": "pihole-FTL", "status": "active"}],
}


def messages(alerts):
    return " | ".join(a["message"] for a in alerts)


def test_report_healthy_without_alerts():
    assert compute_alerts(HEALTHY) == []


@pytest.mark.parametrize("change, expected", [
    ({"disks": [{"point": "/", "usage_pct": 88}]}, "Disk / at 88%"),
    ({"temperature_c": 90}, "Very high temperature"),
    ({"temperature_disks_c": 60}, "Hot disks"),
    ({"ram": {"usage_pct": 97}}, "RAM at 97%"),
    ({"cpu": {"loading_1m": 5, "cores": 2}}, "High load"),
    ({"services": [{"name": "tailscaled", "status": "inactive"}]}, "Service tailscaled: inactive"),
    ({"containers": [{"name": "white", "status": "Up 2 hours (unhealthy)"}]}, "Container white"),
    ({"pools": [{"name": "jellyfin", "health": "DEGRADED", "usage_pct": 10}]}, "Pool ZFS jellyfin: DEGRADED"),
    ({"extra": [{"name": "bot-btc", "status": "stopped"}]}, "bot-btc: stopped"),
])
def test_alerts(change, expected):
    assert expected in messages(compute_alerts({**HEALTHY, **change}))


def test_cleanly_finished_container_does_not_alert():
    assert compute_alerts({"containers": [{"name": "init", "status": "Exited (0) 2 hours ago"}]}) == []
    assert compute_alerts({"containers": [{"name": "x", "status": "Exited (1) 2 hours ago"}]})


def test_report_odd_does_not_break():
    # An agent with bad data must not bring the brain down.
    assert compute_alerts({"disks": [{"usage_pct": "no"}], "cpu": None, "ram": "x"}) == []


def test_agent_silent_warns(db):
    clock = ClockFixed(datetime(2026, 12, 5, 10, 0, tzinfo=ZoneInfo("Europe/Madrid")))
    inf = ReportsAgents(db, "Europe/Madrid", clock)
    inf.save("pihole", HEALTHY)
    assert inf.all_of()["pihole"]["up_to_date"]
    clock.now += timedelta(minutes=30)
    data = inf.all_of()["pihole"]
    assert not data["up_to_date"]
    assert "No news from the agent since 10:00" in messages(data["alerts"])


def test_only_saves_the_last(db):
    inf = ReportsAgents(db, "Europe/Madrid")
    inf.save("pihole", HEALTHY)
    inf.save("pihole", {**HEALTHY, "temperature_c": 50})
    all_of = inf.all_of()
    assert list(all_of) == ["pihole"]
    assert all_of["pihole"]["report"]["temperature_c"] == 50


def test_summary_short():
    r = summary_short({**HEALTHY, "pools": [{"name": "tank", "usage_pct": 61}]})
    assert r == {"cpu_pct": 5, "ram_pct": 40, "temp_c": 45, "disk_max_pct": 61}


# ---------- API ----------

@pytest.fixture
def client(tmp_path):
    cfg = do_config(tmp_path, claude_key="", agent_token=TOKEN_AGENT,
                       machines={"pihole": ("192.0.2.1", (9,))})
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        yield c


def test_agent_sends_report(client):
    r = client.post("/api/agents/report", headers=AGENT,
                     json={"machine": "pihole", "report": {**HEALTHY, "temperature_c": 80}})
    assert r.status_code == 200
    assert "High temperature" in messages(r.json()["alerts"])
    alerts = client.get("/api/alerts", headers=PANEL).json()
    assert alerts[0]["machine"] == "pihole"


def test_token_of_agent_does_not_open_the_panel(client):
    # The agents' token is only good for sending reports.
    assert client.get("/api/agents", headers=AGENT).status_code == 401
    assert client.post("/api/message", headers=AGENT, json={"text": "hello"}).status_code == 401


def test_token_of_panel_does_not_send_reports(client):
    r = client.post("/api/agents/report", headers=PANEL, json={"machine": "x", "report": {}})
    assert r.status_code == 401


def test_no_reports_accepted_without_agent_token(tmp_path):
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        r = c.post("/api/agents/report", headers={"Authorization": "Bearer "}, json={"machine": "x", "report": {}})
        assert r.status_code == 401


def test_report_too_much_big(client):
    r = client.post("/api/agents/report", headers=AGENT,
                     json={"machine": "pihole", "report": {"filler": "x" * 70_000}})
    assert r.status_code == 422


def test_mode_query_rejects_reports(tmp_path):
    cfg = do_config(tmp_path, claude_key="", agent_token=TOKEN_AGENT, mode="query")
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        r = c.post("/api/agents/report", headers=AGENT, json={"machine": "x", "report": {}})
        assert r.status_code == 403


def test_machines_uses_the_agent(client):
    # pihole does not answer over TCP (documentation IP), but its agent does report.
    client.post("/api/agents/report", headers=AGENT, json={"machine": "pihole", "report": HEALTHY})
    d = client.get("/api/machines", headers=PANEL).json()
    eq = d["machines"][0]
    assert eq["online"] and eq["agent"]["temp_c"] == 45
    assert "No alerts" in d["text"]


def test_config_rejects_an_equal_agent_token(monkeypatch):
    from white import config
    monkeypatch.setenv("WHITE_TOKEN", TOKEN)
    monkeypatch.setenv("AGENT_TOKEN", TOKEN)
    with pytest.raises(config.ErrorConfig):
        config.load()


# --- Point 13: signature, 60 s window and "no connection" after missed pulses ---

def test_signature_valid_window_and_repetition():
    from white.signature import Verifier, sign
    t = [1000.0]
    v = Verifier(clock=lambda: t[0])
    f = sign("tok", "1000", "POST", "/api/agents/report", b"{}")
    assert v.check("tok", "1000", f, "POST", "/api/agents/report", b"{}") is None
    assert v.check("tok", "1000", f, "POST", "/api/agents/report", b"{}") == "repeated request"
    assert v.check("tok", "1000", "bad", "POST", "/api/agents/report", b"{}") == "invalid signature"
    assert v.check("tok", "1000", f, "POST", "/api/agents/report", b"{x}") == "invalid signature"
    t[0] = 1100.0
    f2 = sign("tok", "1000", "POST", "/x", b"")
    assert "window" in v.check("tok", "1000", f2, "POST", "/x", b"")


def test_agent_silent_passes_a_without_connection(db):
    clock = ClockFixed(datetime(2026, 12, 5, 10, 0, tzinfo=ZoneInfo("Europe/Madrid")))
    ag = ReportsAgents(db, "Europe/Madrid", clock)
    ag.save("pc", {"interval_s": 60})
    clock.now += timedelta(seconds=70)
    assert ag.all_of()["pc"]["status"] == "amber" and ag.all_of()["pc"]["up_to_date"]
    clock.now += timedelta(seconds=120)
    d = ag.all_of()["pc"]
    assert d["status"] == "red" and not d["up_to_date"]
    assert any("No news" in a["message"] for a in ag.alerts())
