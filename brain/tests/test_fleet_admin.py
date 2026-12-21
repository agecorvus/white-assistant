"""PC power, packages and catalogue apps."""

import pytest

from white.fleet import ErrorTask
from white.fleet import validate_params

from .conftest import COMMON, LOG, PANEL


# ---------- PC power ----------

LOG_PC = {"system": "Fedora 41", "version": "4",
               "capacities": ["ping", "turn_off_machine", "restart_machine", "suspend_machine", "change_system"]}


def test_power_listing_white():
    assert validate_params("change_system", {"system": "Windows"}) == {"system": "windows"}
    assert validate_params("turn_off_machine", {}) == {}
    for wrong in ({"system": "macos"}, {"system": "windows; reboot"}, {}):
        with pytest.raises(ErrorTask):
            validate_params("change_system", wrong)


def test_power_never_to_all_machines(fleet):
    fleet.record("PC", LOG_PC, "")
    fleet.new_token("PC")
    with pytest.raises(ErrorTask, match="never all at once"):
        fleet.order("all_of", "turn_off_machine", {}, True)
    with pytest.raises(ErrorTask, match="dry run"):
        fleet.order("PC", "turn_off_machine", {}, False)


def test_turn_on_machine_valid_the_mac():
    assert validate_params("turn_on_machine", {"mac": "AA-BB-CC-DD-EE-FF"}) == {"mac": "aa:bb:cc:dd:ee:ff"}
    assert validate_params("turn_on_machine", {"mac": "aa:bb:cc:dd:ee:ff"}) == {"mac": "aa:bb:cc:dd:ee:ff"}
    for wrong in ({}, {"mac": "nope"}, {"mac": "aa:bb:cc:dd:ee"}, {"mac": "aa:bb:cc:dd:ee:ff; ls"},
                 {"mac": "aa:bb:cc:dd:ee:ff", "extra": "x"}):
        with pytest.raises(ErrorTask):
            validate_params("turn_on_machine", wrong)


def test_turn_on_never_to_all_and_requires_trial(fleet):
    # The machine that turns it on is pihole; without declared capabilities there is no restriction.
    fleet.record("pihole", {"system": "Debian", "version": "4", "capacities": []}, "")
    fleet.new_token("pihole")
    p = {"mac": "aa:bb:cc:dd:ee:ff"}
    with pytest.raises(ErrorTask, match="never all at once"):
        fleet.order("all_of", "turn_on_machine", p, True)
    with pytest.raises(ErrorTask, match="dry run"):
        fleet.order("pihole", "turn_on_machine", p, False)


def test_api_power_of_pc(fleet_client):
    report = {"machine": "PC", "report": {}, "log": LOG_PC}
    fleet_client.post("/api/agents/report", json=report, headers=COMMON)
    token = fleet_client.post("/api/agents/PC/token", headers=PANEL).json()["token"]
    own = {"Authorization": f"Bearer {token}"}

    def say(text):
        return fleet_client.post("/api/message", json={"text": text, "channel": "api"}, headers=PANEL).json()

    def attend():
        tasks = fleet_client.get("/api/agents/tasks", headers=own).json()["tasks"]
        for t in tasks:
            fleet_client.post(f"/api/agents/tasks/{t['id']}/result", json={"ok": True, "output": "Would do: restart"},
                         headers=own)
        return tasks

    r = say("restart the PC in Windows")
    assert r["via"] == "rule:power" and not r["pending_items"] and "dry run" in r["text"]
    assert say("try restarting the PC in Windows")["via"] == "rule:try_out_power"
    [t] = attend()
    assert t["action"] == "change_system" and t["params"] == {"system": "windows"} and t["trial"]
    assert say("restart the PC in Windows")["pending_items"]
    assert "assigned" in say("yes")["text"]
    t = fleet_client.get("/api/tasks", headers=PANEL).json()[0]
    assert t["action"] == "change_system" and not t["trial"]
    attend()

    assert say("try turning off the computer")["via"] == "rule:try_out_power"
    [t] = attend()
    assert t["action"] == "turn_off_machine" and t["trial"]
    assert say("suspend the PC")["via"] == "rule:power"
    # "boot the PC" without a system still means turning it on (Wake-on-LAN).
    assert say("boot the PC")["via"] != "rule:power"


# ---------- administration: packages and catalogue apps ----------

def test_packages_in_the_listing_white():
    from white.fleet import ACTIONS
    assert not ACTIONS["search_package"].destructive and not ACTIONS["catalog_apps"].destructive
    assert ACTIONS["install_package"].destructive and ACTIONS["install_app"].destructive
    assert validate_params("install_package", {"package": "HTOP"}) == {"package": "htop"}
    for wrong in ("htop; rm -rf /", "-y", "../x", ""):
        with pytest.raises(ErrorTask):
            validate_params("install_package", {"package": wrong})


def test_api_install_package_with_trial_and_confirmation(fleet_client):
    log = {**LOG, "capacities": ["search_package", "install_package", "uninstall_package"]}
    report = {"machine": "pihole", "report": {}, "log": log}
    fleet_client.post("/api/agents/report", json=report, headers=COMMON)
    token = fleet_client.post("/api/agents/pihole/token", headers=PANEL).json()["token"]
    own = {"Authorization": f"Bearer {token}"}
    fleet_client.post("/api/agents/report", json=report, headers=own)

    def say(text):
        return fleet_client.post("/api/message", json={"text": text, "channel": "api"}, headers=PANEL).json()

    def attend(output):
        for t in fleet_client.get("/api/agents/tasks", headers=own).json()["tasks"]:
            fleet_client.post(f"/api/agents/tasks/{t['id']}/result", json={"ok": True, "output": output},
                         headers=own)
        return t

    assert say("Is htop installed on pihole?")["via"] == "rule:search_package"
    t = attend("htop: not installed")
    assert t["action"] == "search_package" and t["params"] == {"package": "htop"}
    r = say("White, install htop on pihole")
    assert r["via"] == "rule:package" and not r["pending_items"] and "dry run" in r["text"]
    assert say("try installing htop on pihole")["via"] == "rule:try_out_package"
    t = attend("Would do: install htop")
    assert t["trial"] and t["action"] == "install_package"
    r = say("install htop on pihole")
    assert r["pending_items"], r
    say("yes")
    t = fleet_client.get("/api/tasks", headers=PANEL).json()[0]
    assert t["action"] == "install_package" and not t["trial"] and t["params"] == {"package": "htop"}
    r = say("remove the immich app from pihole")       # apps are not deleted by voice
    assert r["via"] == "rule:package" and not r["pending_items"] and "web" in r["text"]
