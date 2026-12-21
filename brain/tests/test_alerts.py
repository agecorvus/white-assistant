"""Priority, grouping and silence of the alerts, and the bot report."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from white.agents import compute_alerts
from white.alerts import Notifier, ErrorSilence, group_up, in_band, read_band, sort
from white.main import create_app

from .conftest import TOKEN, do_config

PANEL = {"Authorization": f"Bearer {TOKEN}"}
COMMON = {"Authorization": "Bearer " + "a" * 40}


def test_band():
    f = read_band("23:00-08:00")
    assert in_band(time(23, 30), f) and in_band(time(2, 0), f) and not in_band(time(12, 0), f)
    assert in_band(time(14, 0), read_band("13:00-15:00"))
    assert read_band("") is None
    for wrong in ("23-8", "25:00-08:00", "night"):
        with pytest.raises(ErrorSilence):
            read_band(wrong)


def test_priority_and_grouping():
    alerts = [
        {"machine": "pihole", "level": "alert", "message": "RAM at 95%"},
        {"machine": "minipc", "level": "error", "message": "Service ssh: failed"},
        {"machine": "pihole", "level": "error", "message": "Service ssh: failed"},
        {"machine": "TrueNAS", "level": "alert", "priority": "info", "message": "Task expired"},
    ]
    command = sort(alerts)
    assert [a["priority"] for a in command] == ["urgent", "urgent", "important", "info"]
    groups = group_up(alerts)
    assert groups[0] == {"priority": "urgent", "message": "Service ssh: failed", "machines": ["minipc", "pihole"]}
    assert len(groups) == 3


def test_interrupts_once_and_respects_the_silence(db, clock):
    clock.now = datetime(2026, 12, 4, 23, 30, tzinfo=ZoneInfo("Europe/Madrid"))
    av = Notifier(db, "Europe/Madrid", "23:00-08:00", clock)
    assert av.silence()["active"] and av.silence()["until"].startswith("2026-12-05T08:00")
    important = {"machine": "pihole", "level": "alert", "message": "RAM at 95%"}
    urgent = {"machine": "pihole", "level": "error", "message": "Pool ZFS tank: DEGRADED"}
    info = {"machine": "pihole", "priority": "info", "message": "Task expired"}
    # At night only the urgent one goes out.
    assert [a["message"] for a in av.new_items([important, urgent, info])] == [urgent["message"]]
    assert av.new_items([important, urgent]) == []
    # When the silence ends the important one goes out (with another figure: it is the same alert).
    clock.now = datetime(2026, 12, 5, 8, 5, tzinfo=ZoneInfo("Europe/Madrid"))
    leave = av.new_items([{**important, "message": "RAM at 96%"}, urgent, info])
    assert [a["message"] for a in leave] == ["RAM at 96%"]
    # If it disappears for more than an hour and comes back, it alerts again.
    clock.now += timedelta(hours=2)
    av.new_items([])
    assert av.new_items([urgent])


def test_silence_manual(db, clock):
    av = Notifier(db, "Europe/Madrid", "", clock)
    assert not av.silence()["active"]
    av.mute(90)
    s = av.silence()
    assert s["active"] and s["reason"] == "manual" and s["until"].startswith("2026-12-04T13:30")
    assert av.new_items([{"machine": "x", "level": "alert", "message": "RAM"}]) == []
    av.mute(0)
    assert not av.silence()["active"]
    clock.now += timedelta(minutes=1)
    assert av.new_items([{"machine": "x", "level": "alert", "message": "RAM"}])


def test_alerts_of_bots():
    inf = {"extra": [
        {"name": "bot-trading", "status": "ok", "errors": ["timeout", {"message": "API down"}], "age_s": 30},
        {"name": "backtest", "status": "ok", "age_s": 7300},
        {"name": "fast", "status": "ok", "age_s": 400, "each_s": 60},
    ]}
    texts = [a["message"] for a in compute_alerts(inf)]
    assert "bot-trading: 2 error(s); latest: API down" in texts
    assert "backtest: not updated for 122 min" in texts
    assert any(t.startswith("fast: not updated") for t in texts)


@pytest.fixture
def client(tmp_path):
    cfg = do_config(tmp_path, agent_token="a" * 40, machines={"pihole": ("192.168.1.20", (22,))})
    with TestClient(create_app(cfg, dir_panel=tmp_path)) as c:
        yield c


def say(c, text):
    return c.post("/api/message", json={"text": text, "channel": "api"}, headers=PANEL).json()


def test_api_and_commands(client):
    bot = {"name": "bot-trading", "status": "ok", "mode": "paper", "active": ["BTC", "ETH"],
           "latest_operations": [{"hour": "2026-12-05T10:15:00+01:00", "active": "BTC", "side": "purchase",
                                    "result_pct": 1.2}],
           "errors": [], "age_s": 20}
    inf = {"machine": "pihole", "report": {"services": [{"name": "ssh", "status": "failed"}], "extra": [bot]}}
    assert client.post("/api/agents/report", json=inf, headers=COMMON).status_code == 200

    listing = client.get("/api/alerts", headers=PANEL).json()
    assert listing[0]["priority"] == "urgent"
    r = client.get("/api/alerts/summary", headers=PANEL).json()
    assert r["account"]["urgent"] == 1 and r["groups"][0]["machines"] == ["pihole"]
    assert len(client.get("/api/alerts/new_items", headers=PANEL).json()) == 1
    assert client.get("/api/alerts/new_items", headers=PANEL).json() == []

    r = say(client, "any alerts?")
    assert r["via"] == "rule:alerts" and "1 urgent" in r["text"]
    r = say(client, "silence the alerts for 2 hours")
    assert r["via"] == "rule:mute" and "silenced until" in r["text"]
    assert client.get("/api/alerts/summary", headers=PANEL).json()["silence"]["reason"] == "manual"
    r = say(client, "silence the alerts for half an hour")
    assert r["via"] == "rule:mute"
    r = say(client, "remove the silence")
    assert r["via"] == "rule:remove_silence" and "active again" in r["text"]
    assert client.post("/api/alerts/silence", json={"minutes": 30}, headers=PANEL).json()["active"]
    assert client.post("/api/alerts/silence", json={"minutes": 9999}, headers=PANEL).status_code == 422

    r = say(client, "how is the trading bot doing?")
    assert r["via"] == "rule:bots"
    assert "bot-trading (pihole): ok, paper mode" in r["text"] and "10:15 BTC purchase +1.20%" in r["text"]
    assert "No errors" in r["text"]
