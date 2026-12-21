"""Network devices seen by ARP (phase 2)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from white.alerts import key
from white.db import BaseData
from white.devices import Devices, ErrorDevice, mac_random
from white.main import create_app

from .conftest import TOKEN, ClockFixed, do_config

TOKEN_AGENT = "a" * 40
PANEL = {"Authorization": f"Bearer {TOKEN}"}
AGENT = {"Authorization": f"Bearer {TOKEN_AGENT}"}


def v(ip, mac):
    return {"ip": ip, "mac": mac, "interface": "eno1"}


@pytest.fixture
def network(tmp_path):
    clock = ClockFixed(datetime(2026, 12, 5, 12, 0, tzinfo=ZoneInfo("Europe/Madrid")))
    d = Devices(BaseData(tmp_path / "j.db"), "Europe/Madrid", "192.168.1.0/24",
                     {"pihole": ("192.168.1.11", (22,))}, clock)
    return d, clock


def test_learning_and_unknown_new(network):
    d, clock = network
    assert d.update("TrueNAS", [v("192.168.1.1", "AA:BB:CC:00:11:22"), v("192.168.1.11", "aa:bb:cc:00:00:57")]) == 2
    assert d.alerts() == []                      # it does not alert while learning
    states = {x["ip"]: x["status"] for x in d.listing()}
    assert states == {"192.168.1.1": "not reviewed", "192.168.1.11": "known"}
    assert d.search("pihole")["ip"] == "192.168.1.11"
    clock.now += timedelta(hours=25)
    assert not d.training()[0]
    d.update("TrueNAS", [v("192.168.1.80", "3a:00:00:00:00:80")])
    alerts = d.alerts()
    assert len(alerts) == 1 and "192.168.1.80" in alerts[0]["message"] and "random" in alerts[0]["message"]
    assert d.listing()[0]["status"] == "unknown"   # unknown ones first
    # Knowing it removes the alert.
    d.know("192.168.1.80", "Ana's phone")
    assert d.alerts() == [] and d.search("Ana's phone")["mac"] == "3a:00:00:00:00:80"
    # An unknown device not seen for more than a day stops alerting.
    d.update("TrueNAS", [v("192.168.1.81", "00:11:22:33:44:81")])
    assert len(d.alerts()) == 1
    clock.now += timedelta(hours=25)
    assert d.alerts() == []


def test_filters_what_is_not_the_lan_and_junk(network):
    d, _ = network
    n = d.update("TrueNAS", [v("172.16.0.2", "02:42:ac:10:00:02"), v("192.168.1.9", "00:00:00:00:00:00"),
                                 v("192.168.1.9", "not-a-mac"), "junk", v("x", "aa:bb:cc:dd:ee:ff")])
    assert n == 0 and d.listing() == []
    assert d.update("TrueNAS", "not a list") == 0


def test_ip_change_is_the_same_device(network):
    d, _ = network
    d.update("TrueNAS", [v("192.168.1.20", "aa:aa:aa:aa:aa:aa")])
    d.update("pihole", [v("192.168.1.21", "aa:aa:aa:aa:aa:aa")])
    [x] = d.listing()
    assert x["ip"] == "192.168.1.21" and x["seen_by"] == "pihole"


def test_each_unknown_is_a_separate_alert(network):
    d, clock = network
    d.update("TrueNAS", [v("192.168.1.2", "00:00:00:00:00:01")])
    clock.now += timedelta(hours=25)
    d.update("TrueNAS", [v("192.168.1.3", "00:00:00:00:00:03"), v("192.168.1.4", "00:00:00:00:00:04")])
    keys = {key(a) for a in d.alerts()}
    assert len(keys) == 2


def test_errors_when_learning(network):
    d, _ = network
    with pytest.raises(ErrorDevice):
        d.know("192.168.1.99", "tele")
    d.update("TrueNAS", [v("192.168.1.5", "00:00:00:00:00:05")])
    with pytest.raises(ErrorDevice):
        d.know("192.168.1.5", "")


def test_mac_random():
    assert mac_random("3a:00:00:00:00:00") and mac_random("de:ad:be:ef:00:00")
    assert not mac_random("00:11:22:33:44:55") and not mac_random("")


def test_api_rules_and_alerts(tmp_path):
    cfg = do_config(tmp_path, claude_key="", agent_token=TOKEN_AGENT)
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        inf = {"cpu": {"usage_pct": 1}, "neighbors": [v("192.168.1.66", "00:11:22:33:44:66")]}
        assert c.post("/api/agents/report", headers=AGENT, json={"machine": "TrueNAS", "report": inf}).status_code == 200
        r = c.get("/api/network/devices", headers=PANEL).json()
        assert r["training"] and r["devices"][0]["status"] == "not reviewed"
        m = c.post("/api/message", headers=PANEL, json={"text": "What devices are on the network?"}).json()
        assert m["via"] == "rule:network_devices" and m["tokens"] == 0 and "1 device" in m["text"]
        m = c.post("/api/message", headers=PANEL,
                   json={"text": "White, the device 192.168.1.66 is the living room TV"}).json()
        assert m["via"] == "rule:name_device" and "living room TV" in m["text"], m
        assert c.get("/api/network/devices", headers=PANEL).json()["devices"][0]["name"] == "living room TV"
        r = c.post("/api/network/devices/00:11:22:33:44:66", headers=PANEL, json={"name": "tele"})
        assert r.status_code == 200 and r.json()["name"] == "tele"
        assert c.post("/api/network/devices/192.168.1.200", headers=PANEL, json={"name": "x"}).status_code == 422
        assert c.get("/api/network/devices").status_code == 401
        # "network map" still goes to its place.
        assert c.post("/api/message", headers=PANEL, json={"text": "what machines are there"}).json()["via"] == "rule:network_map"


def test_query_mode_cannot_learn_devices(tmp_path):
    cfg = do_config(tmp_path, claude_key="", mode="query")
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        assert c.post("/api/network/devices/192.168.1.5", headers=PANEL, json={"name": "x"}).status_code == 403
