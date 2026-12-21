"""Reminders by time, by context and when a machine turns on (phase 3)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from white.db import BaseData
from white.main import create_app
from white.reminders import ErrorReminder, Reminders, interpret, words_key

from .conftest import TOKEN, ClockFixed, do_config

PANEL = {"Authorization": f"Bearer {TOKEN}"}
Z = ZoneInfo("Europe/Madrid")
NOW = datetime(2026, 12, 5, 10, 30, tzinfo=Z)   # Saturday, 10:30
MACHINES = {"PC": ("192.168.1.20", (22,)), "pihole": ("192.168.1.11", (22,))}


@pytest.mark.parametrize("phrase, text, at", [
    ("Remind me to call Pedro tomorrow at 9", "call Pedro", "2026-12-06T09:00:00+01:00"),
    ("remind me to water the plants in 20 minutes", "water the plants", "2026-12-05T10:50:00+01:00"),
    ("White, remind me to take the rubbish out at 9:30 at night", "take the rubbish out", "2026-12-05T21:30:00+01:00"),
    ("remind me to take the pill at 9", "take the pill", "2026-12-05T21:00:00+01:00"),  # already past: evening
    ("remind me tomorrow to book an appointment", "book an appointment", "2026-12-06T09:00:00+01:00"),
    ("let me know in an hour to check the oven", "check the oven", "2026-12-05T11:30:00+01:00"),
    ("remind me to pay the rent the day after tomorrow at 8 in the morning", "pay the rent", "2026-12-07T08:00:00+01:00"),
    ("remind me to go to the workshop at 23", "go to the workshop", "2026-12-05T23:00:00+01:00"),
])
def test_interpret_time(phrase, text, at):
    d = interpret(phrase, NOW, MACHINES)
    assert (d["kind"], d["text"], d["at"]) == ("hour", text, at)


def test_interpret_context_and_machine():
    d = interpret("Remind me to buy resistors when I open the Arduino project", NOW, MACHINES)
    assert d["kind"] == "context" and d["text"] == "buy resistors"
    assert d["words"] == ["arduino", "project"]
    d = interpret("remind me to copy the photos when I turn on the PC", NOW, MACHINES)
    assert (d["kind"], d["machine"], d["text"]) == ("machine", "PC", "copy the photos")
    # Talking about the PC without "turning on" is a normal context.
    assert interpret("remind me about the warranty when we talk about the PC", NOW, MACHINES)["kind"] == "context"
    assert words_key("i start with the trading bot") == ["trading", "bot"]


@pytest.mark.parametrize("phrase", ["remind me to buy bread", "remind me when i open the", "remind me at 25",
                                   "remind me in 10 minutes"])
def test_phrases_that_are_not_understood(phrase):
    with pytest.raises(ErrorReminder):
        interpret(phrase, NOW, MACHINES)


@pytest.fixture
def rec(tmp_path):
    clock = ClockFixed(NOW)
    return Reminders(BaseData(tmp_path / "j.db"), "Europe/Madrid", MACHINES, clock), clock


def test_time_reminder_fires_on_time(rec):
    r, clock = rec
    a = r.create("remind me to water in 20 minutes")
    assert r.alerts() == [] and r.active()[0]["status"] == "pending"
    clock.now += timedelta(minutes=21)
    [alert] = r.alerts()
    assert alert["priority"] == "urgent" and alert["message"] == "Reminder: water"
    assert alert["machine"] == f"reminder {a['id']}"
    clock.now += timedelta(hours=13)          # after 12 h it is no longer shown
    assert r.alerts() == [] and r.active() == []


def test_context_fires_with_all_the_words(rec):
    r, _ = rec
    a = r.create("remind me to buy resistors when I open the Arduino project")
    assert r.event("open the project led test") == []                    # "arduino" is missing
    assert r.event("how is the arduino going?") == []                          # "project" is missing
    [s] = r.event("open_project LED test arduino_uno resistor led", "open_project")
    assert s["id"] == a["id"] and s["status"] == "notified" and s["reason"] == "open_project"
    assert r.event("open the project arduino") == []                       # already fired: only once
    r.remove(a["id"])
    assert r.alerts() == []
    with pytest.raises(ErrorReminder):
        r.remove(a["id"])


def test_event_only_between_the_earlier(rec):
    r, _ = rec
    a = r.create("remind me something when i open the workshop")
    assert r.event("open workshop", only=set()) == []
    assert r.event("open workshop", only={a["id"]})[0]["id"] == a["id"]


def test_machine_fires_on_offline_to_online(rec):
    r, _ = rec
    r.create("remind me to copy the photos when I turn on the PC")
    assert r.observe_machines({"PC": True}) == []        # first time: I don't know if it was off
    assert r.observe_machines({"PC": False}) == []
    [s] = r.observe_machines({"PC": True, "pihole": True})
    assert s["text"] == "copy the photos" and "PC" in s["reason"]


# ---------- end to end ----------

@pytest.fixture
def client(tmp_path):
    cfg = do_config(tmp_path, claude_key="", machines={"PC": ("192.0.2.1", (9,))})
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        yield c


def say(c, text):
    return c.post("/api/message", headers=PANEL, json={"text": text, "channel": "panel"}).json()


def test_api_end_to_end(client):
    r = say(client, "Remind me to buy resistors when I open the Arduino project")
    assert r["via"] == "rule:remember" and r["tokens"] == 0
    assert "buy resistors" in r["text"] and "Reminder:" not in r["text"]   # does not fire when created
    id_ = r["data"]["reminder"]["id"]
    r = say(client, "what reminders do I have?")
    assert r["via"] == "rule:list_reminders" and "buy resistors" in r["text"]
    # A message with the words makes it fire, attached to the answer.
    r = say(client, "open the project arduino")
    assert "Reminder: buy resistors" in r["text"] and r["data"]["reminders"][0]["id"] == id_
    alerts = client.get("/api/alerts", headers=PANEL).json()
    assert alerts[0]["priority"] == "urgent" and "buy resistors" in alerts[0]["message"]
    new_items = client.get("/api/alerts/new_items", headers=PANEL).json()
    assert any("buy resistors" in a["message"] for a in new_items)
    r = say(client, f"remove the reminder {id_}")
    assert r["via"] == "rule:remove_reminder" and "emoved" in r["text"]
    assert client.get("/api/reminders", headers=PANEL).json() == []


def test_api_event_of_panel_and_remove(client):
    say(client, "remind me to solder the pins when I open the workshop")
    [s] = client.post("/api/context", headers=PANEL, json={"event": "open workshop"}).json()["reminders"]
    assert s["text"] == "solder the pins"
    assert client.post(f"/api/reminders/{s['id']}/remove", headers=PANEL).status_code == 200
    assert client.post(f"/api/reminders/{s['id']}/remove", headers=PANEL).status_code == 404
    assert client.post("/api/context", json={"event": "x"}).status_code == 401


def test_phrase_bad_and_mode_query(client, tmp_path):
    r = say(client, "remind me to buy bread")
    assert r["via"] == "rule:remember" and "Tell me when" in r["text"]
    cfg = do_config(tmp_path / "c", claude_key="", mode="query")
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        assert "only look things up" in say(c, "remind me something tomorrow")["text"]
        assert c.post("/api/reminders/1/remove", headers=PANEL).status_code == 403
