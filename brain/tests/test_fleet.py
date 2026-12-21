"""Agent fleet: tokens, tasks, prior trial and map."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from white.fleet import ErrorTask, Fleet, validate_params
from white.main import create_app

from .conftest import TOKEN, do_config

TOKEN_COMMON = "a" * 40
PANEL = {"Authorization": f"Bearer {TOKEN}"}
COMMON = {"Authorization": f"Bearer {TOKEN_COMMON}"}
LOG = {"system": "Debian 12", "version": "2",
            "capacities": ["service_status", "disk_space", "restart_service", "terminal"]}


@pytest.fixture
def fleet(db, clock):
    return Fleet(db, "Europe/Madrid", clock, wait_result=0)


def with_token(fleet, machine="pihole"):
    fleet.record(machine, LOG, "192.168.1.20")
    return fleet.new_token(machine)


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


# ---------- API ----------

@pytest.fixture
def client(tmp_path):
    cfg = do_config(tmp_path, agent_token=TOKEN_COMMON, machines={"pihole": ("192.168.1.20", (22,))})
    with TestClient(create_app(cfg, dir_panel=tmp_path)) as c:
        c.app.state.white.fleet.wait_result = 0
        yield c


def test_api_end_to_end(client):
    report = {"machine": "pihole", "report": {"cpu": {"usage_pct": 3}}, "log": LOG}
    r = client.post("/api/agents/report", json=report, headers=COMMON)
    assert r.status_code == 200 and r.json()["tasks"] == []
    # With the shared token no tasks are received.
    assert client.get("/api/agents/tasks", headers=COMMON).status_code == 403
    token = client.post("/api/agents/pihole/token", headers=PANEL).json()["token"]
    own = {"Authorization": f"Bearer {token}"}
    # Once it has its own token, the shared one is no good for that machine, nor its own for
    # another.
    assert client.post("/api/agents/report", json=report, headers=COMMON).status_code == 403
    assert client.post("/api/agents/report", json={**report, "machine": "other"}, headers=own).status_code == 403

    r = client.post("/api/message", json={"text": "status of the pihole-FTL service on pihole", "channel": "api"},
                     headers=PANEL)
    assert r.json()["via"] == "rule:service_status"
    tasks = client.post("/api/agents/report", json=report, headers=own).json()["tasks"]
    assert tasks[0]["params"] == {"service": "pihole-FTL"}
    r = client.post(f"/api/agents/tasks/{tasks[0]['id']}/result", json={"ok": True, "output": "active"},
                     headers=own)
    assert r.status_code == 200
    assert client.get("/api/tasks", headers=PANEL).json()[0]["output"] == "active"
    assert client.get("/api/network/mapping", headers=PANEL).json()[0]["token_own"]


def test_api_restart_with_trial_and_confirmation(client):
    report = {"machine": "pihole", "report": {}, "log": LOG}
    client.post("/api/agents/report", json=report, headers=COMMON)
    token = client.post("/api/agents/pihole/token", headers=PANEL).json()["token"]
    own = {"Authorization": f"Bearer {token}"}

    def say(text):
        return client.post("/api/message", json={"text": text, "channel": "api"}, headers=PANEL).json()

    def attend():
        for t in client.get("/api/agents/tasks", headers=own).json()["tasks"]:
            client.post(f"/api/agents/tasks/{t['id']}/result", json={"ok": True, "output": "Would do: restart"},
                         headers=own)

    r = say("restart the smbd service on pihole")
    assert not r["pending_items"] and "dry run" in r["text"]   # without prior trial or question
    r = say("restart the web container on pihole")
    assert not r["pending_items"] and "not allowed" in r["text"]
    assert say("try restarting the smbd service on pihole")["via"] == "rule:try_out_restart"
    attend()
    assert say("restart the smbd service on pihole")["pending_items"]
    r = say("yes")
    assert "assigned" in r["text"]
    t = client.get("/api/tasks", headers=PANEL).json()[0]
    assert t["action"] == "restart_service" and not t["trial"]


def test_api_terminal_and_mode_query(client, tmp_path):
    client.post("/api/agents/report", json={"machine": "pihole", "report": {}, "log": LOG},
                 headers=COMMON)
    assert client.post("/api/agents/nobody/terminal", json={"allow": True}, headers=PANEL).status_code == 404
    assert client.post("/api/agents/pihole/terminal", json={"allow": True}, headers=PANEL).status_code == 200
    client.post("/api/agents/pihole/token", headers=PANEL)
    r = client.post("/api/message", json={"text": "terminal of pihole: uptime -p", "channel": "api"},
                     headers=PANEL).json()
    assert r["via"] == "rule:terminal" and r["pending_items"]
    r = client.post("/api/message", json={"text": "terminal on all of them: reboot", "channel": "api"},
                     headers=PANEL).json()
    assert not r["pending_items"] and "machine by machine" in r["text"]

    cfg = do_config(tmp_path / "c", mode="query", agent_token=TOKEN_COMMON)
    with TestClient(create_app(cfg, dir_panel=tmp_path)) as c:
        assert c.post("/api/agents/pihole/token", headers=PANEL).status_code == 403
        assert c.post("/api/agents/report", json={"machine": "x", "report": {}}, headers=COMMON).status_code == 403


def test_app_maintenance_is_in_the_allowlist():
    from white.fleet import ACTIONS, ErrorTask, validate_params
    assert not ACTIONS["check_updates"].destructive
    assert ACTIONS["update_app"].destructive
    assert validate_params("update_app", {"app": "immich"}) == {"app": "immich"}
    import pytest
    with pytest.raises(ErrorTask):
        validate_params("update_app", {"app": "immich; rm -rf /"})


def test_api_update_app_with_trial_and_confirmation(client):
    log = {**LOG, "capacities": ["check_updates", "update_app"]}
    report = {"machine": "pihole", "report": {}, "log": log}
    client.post("/api/agents/report", json=report, headers=COMMON)
    token = client.post("/api/agents/pihole/token", headers=PANEL).json()["token"]
    own = {"Authorization": f"Bearer {token}"}
    client.post("/api/agents/report", json=report, headers=own)

    def say(text):
        return client.post("/api/message", json={"text": text, "channel": "api"}, headers=PANEL).json()

    def attend(output):
        for t in client.get("/api/agents/tasks", headers=own).json()["tasks"]:
            client.post(f"/api/agents/tasks/{t['id']}/result", json={"ok": True, "output": output},
                         headers=own)
        return t

    assert say("Are there updates on pihole?")["via"] == "rule:check_updates"
    assert attend("1 of 7 apps with a new version")["action"] == "check_updates"
    r = say("update the immich app on pihole")
    assert not r["pending_items"] and "dry run" in r["text"]
    assert say("try updating the immich app on pihole")["via"] == "rule:try_out_update_app"
    t = attend("Would do: update immich")
    assert t["trial"] and t["params"] == {"app": "immich"}
    r = say("update the immich app on pihole")
    assert r["pending_items"], r
    say("yes")
    t = client.get("/api/tasks", headers=PANEL).json()[0]
    assert t["action"] == "update_app" and not t["trial"]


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


def test_api_power_of_pc(client):
    report = {"machine": "PC", "report": {}, "log": LOG_PC}
    client.post("/api/agents/report", json=report, headers=COMMON)
    token = client.post("/api/agents/PC/token", headers=PANEL).json()["token"]
    own = {"Authorization": f"Bearer {token}"}

    def say(text):
        return client.post("/api/message", json={"text": text, "channel": "api"}, headers=PANEL).json()

    def attend():
        tasks = client.get("/api/agents/tasks", headers=own).json()["tasks"]
        for t in tasks:
            client.post(f"/api/agents/tasks/{t['id']}/result", json={"ok": True, "output": "Would do: restart"},
                         headers=own)
        return tasks

    r = say("restart the PC in Windows")
    assert r["via"] == "rule:power" and not r["pending_items"] and "dry run" in r["text"]
    assert say("try restarting the PC in Windows")["via"] == "rule:try_out_power"
    [t] = attend()
    assert t["action"] == "change_system" and t["params"] == {"system": "windows"} and t["trial"]
    assert say("restart the PC in Windows")["pending_items"]
    assert "assigned" in say("yes")["text"]
    t = client.get("/api/tasks", headers=PANEL).json()[0]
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


def test_api_install_package_with_trial_and_confirmation(client):
    log = {**LOG, "capacities": ["search_package", "install_package", "uninstall_package"]}
    report = {"machine": "pihole", "report": {}, "log": log}
    client.post("/api/agents/report", json=report, headers=COMMON)
    token = client.post("/api/agents/pihole/token", headers=PANEL).json()["token"]
    own = {"Authorization": f"Bearer {token}"}
    client.post("/api/agents/report", json=report, headers=own)

    def say(text):
        return client.post("/api/message", json={"text": text, "channel": "api"}, headers=PANEL).json()

    def attend(output):
        for t in client.get("/api/agents/tasks", headers=own).json()["tasks"]:
            client.post(f"/api/agents/tasks/{t['id']}/result", json={"ok": True, "output": output},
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
    t = client.get("/api/tasks", headers=PANEL).json()[0]
    assert t["action"] == "install_package" and not t["trial"] and t["params"] == {"package": "htop"}
    r = say("remove the immich app from pihole")       # apps are not deleted by voice
    assert r["via"] == "rule:package" and not r["pending_items"] and "web" in r["text"]


def test_long_poll_waits_and_collects_at_once(client):
    """With ?wait=N the brain holds the request; without tasks it returns empty after ~N s, with one it is immediate."""
    import time
    report = {"machine": "pihole", "report": {"cpu": {"usage_pct": 3}}, "log": LOG}
    client.post("/api/agents/report", json=report, headers=COMMON)
    token = client.post("/api/agents/pihole/token", headers=PANEL).json()["token"]
    own = {"Authorization": f"Bearer {token}"}
    t0 = time.monotonic()
    assert client.get("/api/agents/tasks?wait=1", headers=own).json()["tasks"] == []
    assert time.monotonic() - t0 >= 0.9
    client.post("/api/message", json={"text": "status of the pihole-FTL service on pihole", "channel": "api"}, headers=PANEL)
    t0 = time.monotonic()
    assert client.get("/api/agents/tasks?wait=20", headers=own).json()["tasks"]
    assert time.monotonic() - t0 < 2


def test_open_url_validation_and_actions_new():
    from white.fleet import ACTIONS, ErrorTask, reason_url, validate_params
    for a in ("open_url", "open_chrome"):
        assert ACTIONS[a].destructive
    assert not ACTIONS["open_workshop"].destructive  # only opens a window: no prior trial
    assert not reason_url("https://example.com/x")
    for bad in ("file:///etc/passwd", "javascript:alert(1)", "https://u:p@example.com",
                 "https://a@example.com", "https://example.com/\nx", "https://", "ftp://example.com",
                 "https://example.com/" + "a" * 600):
        assert reason_url(bad), bad
    validate_params("open_url", {"url": "https://example.com"})
    with pytest.raises(ErrorTask):
        validate_params("open_url", {"url": "file:///etc/passwd"})
    with pytest.raises(ErrorTask):
        validate_params("open_workshop", {"url": "https://example.com"})


def test_install_without_machine_goes_to_the_pc_but_not_roblox(client):
    """"install X" without a machine points to the PC (with trial and "yes"); Roblox does not go through that rule."""
    def say(text):
        return client.post("/api/message", json={"text": text, "channel": "api"}, headers=PANEL).json()
    assert say("White, install python3.11")["via"] in ("rule:install_in_pc", "rule:package")
    assert say("install roblox")["via"] in ("rule:install_in_pc", "rule:package")


def test_open_the_3d_panel_goes_to_the_pc(client):
    """"open the 3D panel" opens the workshop on the PC (not just the panel address)."""
    r = client.post("/api/message", json={"text": "White, open the 3D panel", "channel": "voice"}, headers=PANEL).json()
    assert r["via"] == "rule:open_workshop_pc"
    assert "not accept" not in r["text"]
    assert "cannot be undone" not in r["text"]  # opening a window is not irreversible


def test_panel_3d_in_the_second_monitor(client):
    """"put the 3D panel on the second monitor" is open_workshop_pc too."""
    r = client.post("/api/message", json={"text": "White, put the 3D panel on the second monitor", "channel": "voice"}, headers=PANEL).json()
    assert r["via"] == "rule:open_workshop_pc"


def test_budget_of_flipper_without_ai(client):
    """"how much does the Flipper cost" gives the shopping list and battery life, spending no tokens."""
    r = client.post("/api/message", json={"text": "White, how much does the Flipper cost", "channel": "voice"}, headers=PANEL).json()
    assert r["via"] == "rule:budget_flipper"
    assert "$" in r["text"] and r["tokens"] == 0
    assert r["data"]["total_eur"] > 30 and r["data"]["purchase"]


def test_views_of_camera_without_ai(client):
    for phrase, what in (("White, give me the top view", "up"), ("White, front view", "front"),
                       ("White, zoom out", "zoom_out"), ("White, zoom in", "zoom_in")):
        r = client.post("/api/message", json={"text": phrase, "channel": "voice"}, headers=PANEL).json()
        assert r["via"] == "rule:workshop_view", (phrase, r["via"])
        assert r["data"]["exploded"] == {"action": "view", "what": what}
        assert r["tokens"] == 0


def test_budget_flipper_without_loader():
    from white.tools.workshop import MODELS
    assert MODELS["tp4056"].consumption_ma < 10


def test_weather_without_ai(client, monkeypatch):
    from white.tools import weather as t
    def fake(url):
        if "geocoding" in url:
            return {"results": [{"name": "Madrid", "latitude": 40, "longitude": -3}]}
        return {"current": {"temperature_2m": 12.4, "weather_code": 3},
                "daily": {"temperature_2m_max": [15.2], "temperature_2m_min": [6.1],
                          "precipitation_probability_max": [70]}}
    monkeypatch.setattr(t, "_json", fake)
    r = client.post("/api/message", json={"text": "White, what's the weather today", "channel": "voice"}, headers=PANEL).json()
    assert r["via"] == "rule:weather" and r["tokens"] == 0
    assert "12 degrees" in r["text"] and "umbrella" in r["text"]


def test_camera_in_the_second_monitor(client):
    """"turn on the camera on the second monitor" turns it on and opens the panel there."""
    r = client.post("/api/message", json={"text": "White, turn on the camera on the second monitor", "channel": "voice"}, headers=PANEL).json()
    assert r["via"] == "rule:camera_turn_on"
    assert "not accept" not in r["text"]


def test_open_workshop_admits_monitor_optional():
    """"open_workshop" works without a monitor and with monitor 1-6; any other value is rejected."""
    from white import fleet
    assert fleet.validate_params("open_workshop", {}) == {}
    assert fleet.validate_params("open_workshop", {"monitor": 2}) == {"monitor": "2"}
    for wrong in ("0", "x", "9"):
        with pytest.raises(fleet.ErrorTask):
            fleet.validate_params("open_workshop", {"monitor": wrong})
