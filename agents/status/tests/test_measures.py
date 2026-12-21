"""What the agent measures and how it reads its configuration."""

import json

from white_agent import measures
from white_agent.config import listing, read_config


def test_read_config(tmp_path):
    f = tmp_path / "a.env"
    f.write_text("# comment\nMACHINE=pihole\nAGENT_TOKEN='abc'\nSERVICES=a, b\n")
    cfg = read_config(str(f))
    assert cfg["MACHINE"] == "pihole" and cfg["AGENT_TOKEN"] == "abc"
    assert listing(cfg["SERVICES"]) == ["a", "b"]


def test_report_basic(tmp_path):
    inf = measures.report({"DISKS": "/,/missing"})
    assert 0 <= inf["cpu"]["usage_pct"] <= 100
    assert 0 < inf["ram"]["usage_pct"] < 100
    assert inf["disks"][1] == {"point": "/missing", "error": "does not exist"}
    json.dumps(inf)  # it can be sent as it is


def test_bot_extras(tmp_path):
    (tmp_path / "bot-btc.json").write_text('{"status": "ok", "pnl_day": 1.5}')
    (tmp_path / "broken.json").write_text("{not json")
    extra = measures.read_extra(str(tmp_path))
    assert extra[0]["name"] == "bot-btc" and extra[0]["pnl_day"] == 1.5
    assert extra[1]["status"] == "unreadable JSON"


def test_service_that_does_not_exist():
    r = measures.measure_services(["no-such-service-white"])
    assert r[0]["status"] != "active"


def test_read_arp(tmp_path):
    f = tmp_path / "arp"
    f.write_text(
        "IP address       HW type     Flags       HW address            Mask     Device\n"
        "192.168.1.1      0x1         0x2         AA:BB:CC:00:11:22     *        eno1\n"
        "192.168.1.77     0x1         0x0         00:00:00:00:00:00     *        eno1\n"
        "172.16.0.2       0x1         0x2         02:42:ac:10:00:02     *        br-abc\n"
        "broken line\n")
    v = measures.read_arp(str(f))
    assert v == [{"ip": "192.168.1.1", "mac": "aa:bb:cc:00:11:22", "interface": "eno1"},
                 {"ip": "172.16.0.2", "mac": "02:42:ac:10:00:02", "interface": "br-abc"}]
    assert measures.read_arp(str(tmp_path / "missing")) == []
    assert "neighbors" in measures.report({"ARP": "1"}) and "neighbors" not in measures.report({})


def test_status_by_cgroup_without_unit_is_unknown():
    assert measures._status_by_cgroup("no-such-service-xyz") == "unknown"
