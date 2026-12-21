"""Agent fleet: allowlist, tokens, tasks, prior trial and map."""

from datetime import timedelta
import pytest

from white.fleet import ErrorTask
from white.fleet import validate_params

from .conftest import LOG, TOKEN_COMMON, with_token


# ---------- allowlist ----------

@pytest.mark.parametrize("action, params", [
    ("delete_everything", {}),
    ("service_status", {}),
    ("service_status", {"service": "smbd; rm -rf /"}),
    ("ping", {"host": "1.1.1.1 && reboot"}),
    ("service_status", {"service": "smbd", "extra": "x"}),
    ("terminal", {"command": "one\ntwo"}),
])
def test_listing_white_rejects(action, params):
    with pytest.raises(ErrorTask):
        validate_params(action, params)


def test_listing_white_accepts():
    assert validate_params("service_status", {"service": "pihole-FTL"}) == {"service": "pihole-FTL"}
    assert validate_params("disk_space", {}) == {}


# ---------- tokens ----------

def test_token_own(fleet):
    token = with_token(fleet)
    assert fleet.identify(token, TOKEN_COMMON) == "pihole"
    assert fleet.identify(TOKEN_COMMON, TOKEN_COMMON) == "*"
    assert fleet.identify("other", TOKEN_COMMON) is None
    # Only the fingerprint is stored.
    with fleet.db.cursor() as cur:
        assert token not in str(tuple(cur.execute("SELECT * FROM agents_log").fetchall()[0]))
    # A new one invalidates the previous one.
    new = fleet.new_token("pihole")
    assert fleet.identify(token, TOKEN_COMMON) is None
    assert fleet.identify(new, TOKEN_COMMON) == "pihole"


def test_no_tasks_without_own_token(fleet):
    fleet.record("pihole", LOG, "")
    with pytest.raises(ErrorTask, match="token of its own"):
        fleet.order("pihole", "disk_space", {}, False)


# ---------- tasks ----------

def test_cycle_of_one_task(fleet):
    with_token(fleet)
    [id_] = fleet.order("PIHOLE", "service_status", {"service": "pihole-FTL"}, False)
    tasks = fleet.collect("pihole")
    assert tasks == [{"id": id_, "action": "service_status", "params": {"service": "pihole-FTL"}, "trial": False}]
    assert fleet.collect("pihole") == []          # not delivered twice
    assert not fleet.result("other", id_, True, "x")   # not theirs
    assert fleet.result("pihole", id_, True, "active")
    assert not fleet.result("pihole", id_, True, "again")
    assert fleet.task(id_)["status"] == "done"


def test_capacities_of_agent(fleet):
    with_token(fleet)
    with pytest.raises(ErrorTask, match="not allowed"):
        fleet.order("pihole", "containers", {}, False)


def test_destructive_requires_trial(fleet, clock):
    with_token(fleet)
    p = {"service": "smbd"}
    with pytest.raises(ErrorTask, match="dry run"):
        fleet.order("pihole", "restart_service", p, False)
    [id_] = fleet.order("pihole", "restart_service", p, True)
    fleet.collect("pihole")
    # A failed trial does not count.
    fleet.result("pihole", id_, False, "does not exist")
    with pytest.raises(ErrorTask):
        fleet.order("pihole", "restart_service", p, False)
    [id_] = fleet.order("pihole", "restart_service", p, True)
    fleet.collect("pihole")
    fleet.result("pihole", id_, True, "Would do: systemctl restart smbd")
    assert fleet.order("pihole", "restart_service", p, False)
    # The trial is for that service, not another one.
    with pytest.raises(ErrorTask):
        fleet.order("pihole", "restart_service", {"service": "ssh"}, False)
    # And it expires after 30 minutes.
    clock.now += timedelta(minutes=31)
    with pytest.raises(ErrorTask):
        fleet.order("pihole", "restart_service", p, False)


def test_several_machines_requires_trial(fleet):
    with_token(fleet, "pihole")
    with_token(fleet, "minipc")
    with pytest.raises(ErrorTask, match="dry run"):
        fleet.order("all_of", "disk_space", {}, False)
    ids = fleet.order("all_of", "disk_space", {}, True)
    assert len(ids) == 2


def test_terminal_authorized_by_machine(fleet):
    with_token(fleet)
    with pytest.raises(ErrorTask, match="not authorised"):
        fleet.order("pihole", "terminal", {"command": "uptime"}, False)
    fleet.allow_terminal("pihole", True)
    assert fleet.order("pihole", "terminal", {"command": "uptime"}, False)
    with pytest.raises(ErrorTask):
        fleet.allow_terminal("nobody", True)


def test_agent_silent_expires_and_warns_without_retry(fleet, clock):
    with_token(fleet)
    [id_] = fleet.order("pihole", "disk_space", {}, False)
    clock.now += timedelta(minutes=11)
    assert fleet.collect("pihole") == []
    assert fleet.task(id_)["status"] == "expired"
    assert any("expired" in a["message"] for a in fleet.alerts({"pihole": ("1.2.3.4", (22,))}))
    clock.now += timedelta(hours=2)
    assert not any("expired" in a["message"] for a in fleet.alerts({"pihole": ("1.2.3.4", (22,))}))


# ---------- map ----------

def test_mapping_known_new_items_and_silent(fleet):
    fleet.record("pihole", LOG, "192.168.1.20")
    fleet.record("intruso", {"system": "?"}, "192.168.1.99")
    machines = {"pihole": ("192.168.1.20", (22,)), "PC": ("192.168.1.30", (3389,))}
    reports = {"pihole": {"up_to_date": False, "ts": "2026-12-04T11:00:00+01:00"}}
    nodes = {n["name"]: n for n in fleet.mapping(machines, reports)}
    assert set(nodes) == {"pihole", "PC", "intruso"}
    assert nodes["intruso"]["new"] and not nodes["pihole"]["new"]
    assert nodes["pihole"]["vanished"] and nodes["pihole"]["system"] == "Debian 12"
    assert not nodes["PC"]["agent"]
    assert any(a["machine"] == "intruso" for a in fleet.alerts(machines))
