"""Agent fleet through the web API."""

from fastapi.testclient import TestClient

from white.main import create_app

from .conftest import COMMON, LOG, PANEL, TOKEN_COMMON, do_config


def test_api_end_to_end(fleet_client):
    report = {"machine": "pihole", "report": {"cpu": {"usage_pct": 3}}, "log": LOG}
    r = fleet_client.post("/api/agents/report", json=report, headers=COMMON)
    assert r.status_code == 200 and r.json()["tasks"] == []
    # With the shared token no tasks are received.
    assert fleet_client.get("/api/agents/tasks", headers=COMMON).status_code == 403
    token = fleet_client.post("/api/agents/pihole/token", headers=PANEL).json()["token"]
    own = {"Authorization": f"Bearer {token}"}
    # Once it has its own token, the shared one is no good for that machine, nor its own for
    # another.
    assert fleet_client.post("/api/agents/report", json=report, headers=COMMON).status_code == 403
    assert fleet_client.post("/api/agents/report", json={**report, "machine": "other"}, headers=own).status_code == 403

    r = fleet_client.post("/api/message", json={"text": "status of the pihole-FTL service on pihole", "channel": "api"},
                     headers=PANEL)
    assert r.json()["via"] == "rule:service_status"
    tasks = fleet_client.post("/api/agents/report", json=report, headers=own).json()["tasks"]
    assert tasks[0]["params"] == {"service": "pihole-FTL"}
    r = fleet_client.post(f"/api/agents/tasks/{tasks[0]['id']}/result", json={"ok": True, "output": "active"},
                     headers=own)
    assert r.status_code == 200
    assert fleet_client.get("/api/tasks", headers=PANEL).json()[0]["output"] == "active"
    assert fleet_client.get("/api/network/mapping", headers=PANEL).json()[0]["token_own"]


def test_api_restart_with_trial_and_confirmation(fleet_client):
    report = {"machine": "pihole", "report": {}, "log": LOG}
    fleet_client.post("/api/agents/report", json=report, headers=COMMON)
    token = fleet_client.post("/api/agents/pihole/token", headers=PANEL).json()["token"]
    own = {"Authorization": f"Bearer {token}"}

    def say(text):
        return fleet_client.post("/api/message", json={"text": text, "channel": "api"}, headers=PANEL).json()

    def attend():
        for t in fleet_client.get("/api/agents/tasks", headers=own).json()["tasks"]:
            fleet_client.post(f"/api/agents/tasks/{t['id']}/result", json={"ok": True, "output": "Would do: restart"},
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
    t = fleet_client.get("/api/tasks", headers=PANEL).json()[0]
    assert t["action"] == "restart_service" and not t["trial"]


def test_api_terminal_and_mode_query(fleet_client, tmp_path):
    fleet_client.post("/api/agents/report", json={"machine": "pihole", "report": {}, "log": LOG},
                 headers=COMMON)
    assert fleet_client.post("/api/agents/nobody/terminal", json={"allow": True}, headers=PANEL).status_code == 404
    assert fleet_client.post("/api/agents/pihole/terminal", json={"allow": True}, headers=PANEL).status_code == 200
    fleet_client.post("/api/agents/pihole/token", headers=PANEL)
    r = fleet_client.post("/api/message", json={"text": "terminal of pihole: uptime -p", "channel": "api"},
                     headers=PANEL).json()
    assert r["via"] == "rule:terminal" and r["pending_items"]
    r = fleet_client.post("/api/message", json={"text": "terminal on all of them: reboot", "channel": "api"},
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


def test_api_update_app_with_trial_and_confirmation(fleet_client):
    log = {**LOG, "capacities": ["check_updates", "update_app"]}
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
    t = fleet_client.get("/api/tasks", headers=PANEL).json()[0]
    assert t["action"] == "update_app" and not t["trial"]
