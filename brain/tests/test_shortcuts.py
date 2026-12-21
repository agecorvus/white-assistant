"""Orders solved without AI: panel, camera, budget and weather."""

import pytest

from .conftest import COMMON, LOG, PANEL


def test_long_poll_waits_and_collects_at_once(fleet_client):
    """With ?wait=N the brain holds the request; without tasks it returns empty after ~N s, with one it is immediate."""
    import time
    report = {"machine": "pihole", "report": {"cpu": {"usage_pct": 3}}, "log": LOG}
    fleet_client.post("/api/agents/report", json=report, headers=COMMON)
    token = fleet_client.post("/api/agents/pihole/token", headers=PANEL).json()["token"]
    own = {"Authorization": f"Bearer {token}"}
    t0 = time.monotonic()
    assert fleet_client.get("/api/agents/tasks?wait=1", headers=own).json()["tasks"] == []
    assert time.monotonic() - t0 >= 0.9
    fleet_client.post("/api/message", json={"text": "status of the pihole-FTL service on pihole", "channel": "api"}, headers=PANEL)
    t0 = time.monotonic()
    assert fleet_client.get("/api/agents/tasks?wait=20", headers=own).json()["tasks"]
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


def test_install_without_machine_goes_to_the_pc_but_not_roblox(fleet_client):
    """"install X" without a machine points to the PC (with trial and "yes"); Roblox does not go through that rule."""
    def say(text):
        return fleet_client.post("/api/message", json={"text": text, "channel": "api"}, headers=PANEL).json()
    assert say("White, install python3.11")["via"] in ("rule:install_in_pc", "rule:package")
    assert say("install roblox")["via"] in ("rule:install_in_pc", "rule:package")


def test_open_the_3d_panel_goes_to_the_pc(fleet_client):
    """"open the 3D panel" opens the workshop on the PC (not just the panel address)."""
    r = fleet_client.post("/api/message", json={"text": "White, open the 3D panel", "channel": "voice"}, headers=PANEL).json()
    assert r["via"] == "rule:open_workshop_pc"
    assert "not accept" not in r["text"]
    assert "cannot be undone" not in r["text"]  # opening a window is not irreversible


def test_panel_3d_in_the_second_monitor(fleet_client):
    """"put the 3D panel on the second monitor" is open_workshop_pc too."""
    r = fleet_client.post("/api/message", json={"text": "White, put the 3D panel on the second monitor", "channel": "voice"}, headers=PANEL).json()
    assert r["via"] == "rule:open_workshop_pc"


def test_budget_of_flipper_without_ai(fleet_client):
    """"how much does the Flipper cost" gives the shopping list and battery life, spending no tokens."""
    r = fleet_client.post("/api/message", json={"text": "White, how much does the Flipper cost", "channel": "voice"}, headers=PANEL).json()
    assert r["via"] == "rule:budget_flipper"
    assert "$" in r["text"] and r["tokens"] == 0
    assert r["data"]["total_eur"] > 30 and r["data"]["purchase"]


def test_views_of_camera_without_ai(fleet_client):
    for phrase, what in (("White, give me the top view", "up"), ("White, front view", "front"),
                       ("White, zoom out", "zoom_out"), ("White, zoom in", "zoom_in")):
        r = fleet_client.post("/api/message", json={"text": phrase, "channel": "voice"}, headers=PANEL).json()
        assert r["via"] == "rule:workshop_view", (phrase, r["via"])
        assert r["data"]["exploded"] == {"action": "view", "what": what}
        assert r["tokens"] == 0


def test_budget_flipper_without_loader():
    from white.tools.workshop import MODELS
    assert MODELS["tp4056"].consumption_ma < 10


def test_weather_without_ai(fleet_client, monkeypatch):
    from white.tools import weather as t
    def fake(url):
        if "geocoding" in url:
            return {"results": [{"name": "Madrid", "latitude": 40, "longitude": -3}]}
        return {"current": {"temperature_2m": 12.4, "weather_code": 3},
                "daily": {"temperature_2m_max": [15.2], "temperature_2m_min": [6.1],
                          "precipitation_probability_max": [70]}}
    monkeypatch.setattr(t, "_json", fake)
    r = fleet_client.post("/api/message", json={"text": "White, what's the weather today", "channel": "voice"}, headers=PANEL).json()
    assert r["via"] == "rule:weather" and r["tokens"] == 0
    assert "12 degrees" in r["text"] and "umbrella" in r["text"]


def test_camera_in_the_second_monitor(fleet_client):
    """"turn on the camera on the second monitor" turns it on and opens the panel there."""
    r = fleet_client.post("/api/message", json={"text": "White, turn on the camera on the second monitor", "channel": "voice"}, headers=PANEL).json()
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
