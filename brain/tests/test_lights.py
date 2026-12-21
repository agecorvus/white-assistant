"""Point 14: green, amber and red lights per machine."""
import pytest
from fastapi.testclient import TestClient

from white import lights
from white.main import create_app
from .conftest import TOKEN, do_config

HEALTHY = {"cpu": {"usage_pct": 5, "loading_1m": 0.3, "cores": 2}, "ram": {"usage_pct": 40},
        "temperature_c": 45, "disks": [{"point": "/", "usage_pct": 30}], "services": []}


def ag(report, up_to_date=True, lost=0, alerts=()):
    return {"ts": "2026-01-01T08:00:00", "up_to_date": up_to_date, "pulses_lost": lost,
            "report": report, "alerts": list(alerts)}


def test_green():
    assert lights.evaluate(True, ag(HEALTHY)) == ("green", [])


@pytest.mark.parametrize("change, status", [
    ({"disks": [{"point": "/", "usage_pct": 80}]}, "amber"),
    ({"disks": [{"point": "/", "usage_pct": 90}]}, "red"),
    ({"temperature_c": 78}, "amber"),
    ({"temperature_c": 90}, "red"),
])
def test_thresholds(change, status):
    assert lights.evaluate(True, ag({**HEALTHY, **change}))[0] == status


def test_no_connection_is_red():
    est, reasons = lights.evaluate(True, ag(HEALTHY, up_to_date=False))
    assert est == "red" and "No connection" in reasons[0]


def test_pulses_lost_amber_and_alert_error_red():
    assert lights.evaluate(True, ag(HEALTHY, lost=1))[0] == "amber"
    assert lights.evaluate(True, ag(HEALTHY, alerts=[{"level": "error", "message": "Service x down"}]))[0] == "red"


def test_without_agent_depends_on_ping():
    assert lights.evaluate(True, None)[0] == "green"
    assert lights.evaluate(False, None)[0] == "red"


def test_cards_ordered_and_with_icon():
    t = lights.cards({"a": ("1.1.1.1", [22]), "b": ("1.1.1.2", [22])}, {"a": True, "b": False}, {}, None)
    assert [x["name"] for x in t] == ["b", "a"]
    assert t[0]["icon"] == "✖" and t[0]["text"] == "Failure" and t[1]["text"] == "All good"


def _client(tmp_path):
    return TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no"))


def test_api_simulated_has_the_three_states(tmp_path):
    with _client(tmp_path) as c:
        r = c.get("/api/lights?simulated=1", headers={"Authorization": f"Bearer {TOKEN}"})
        assert {e["status"] for e in r.json()["machines"]} == {"green", "amber", "red"}
        assert c.get("/api/lights?simulated=1").status_code in (401, 403)


def test_api_real_returns_listing(tmp_path):
    with _client(tmp_path) as c:
        r = c.get("/api/lights", headers={"Authorization": f"Bearer {TOKEN}"})
        assert r.status_code == 200 and isinstance(r.json()["machines"], list)
