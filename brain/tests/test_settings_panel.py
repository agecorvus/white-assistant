"""Settings from the panel (robustness)."""

import pytest
from fastapi.testclient import TestClient

from white.panel_settings import ErrorSettings, validate
from white.tools import load_all_of
from white.main import create_app

from .conftest import TOKEN, do_config
from .test_tools import do_white

ADMIN = {"Authorization": f"Bearer {TOKEN}"}


def test_validate():
    h = load_all_of()
    assert validate({"tone": "humor", "silence": "22:00-07:30"}, h) == {"tone": "humor", "silence": "22:00-07:30"}
    for wrong in [{"tone": "shouty"}, {"silence": "25:00-08:00"}, {"name": ""}, {"name": "<script>"},
                 {"limits": {"claude": {"daily": 20, "monthly": 10}}}, {"limits": {"claude": {"daily": -1, "monthly": 1}}},
                 {"limits": {"other": {"daily": 1, "monthly": 2}}}, {"sphere": {"color": "red; drop"}},
                 {"permissions": {"no_exists": {"enabled": False}}}, {"cosa_odd": 1},
                 {"permissions": {"delete_history": {"confirm": False}}}]:   # a built-in confirmation is not removed
        with pytest.raises(ErrorSettings):
            validate(wrong, h)


def test_applies_live_and_resets(tmp_path, db):
    j = do_white(tmp_path, db)
    j.settings.save({"treatment": "Captain", "name": "Zero",
                       "limits": {"claude": {"daily": 0.5, "monthly": 5}}}, j.tools)
    j.refresh_settings()
    assert j.cfg.treatment == "Captain" and j.cfg.name == "Zero" and j.cfg.limits["claude"].daily == 0.5
    assert j.spending.cfg.limits["claude"].monthly == 5   # spending control sees the same
    assert "Captain" in j.message("hello", "panel").text
    j.settings.reset()
    j.refresh_settings()
    assert j.cfg.treatment == "Master" and j.cfg.limits["claude"].daily == 1.0


def test_permissions_only_harden(tmp_path, db):
    j = do_white(tmp_path, db, family={"f" * 40: "ana"})
    j.settings.save({"permissions": {"silence_alerts": {"confirm": True},
                                    "date_time": {"only_admin": True},
                                    "show_spending": {"enabled": False}}}, j.tools)
    res, pend = j.run("silence_alerts", {"minutes": 10}, "user", "panel")
    assert pend and "confirmation" in res.text            # now asks for a "yes"
    res, _ = j.run("date_time", {}, "ana", "panel")
    assert not res.ok and "administrator" in res.text     # the family no longer can
    assert j.run("date_time", {}, "user", "panel")[0].ok
    res, _ = j.run("show_spending", {}, "user", "panel")
    assert not res.ok and "turned off" in res.text
    assert "show_spending" not in [h.name for h in j.available()]


def test_api_config(tmp_path):
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        d = c.get("/api/config", headers=ADMIN).json()
        assert d["values"]["treatment"] == "Master" and "serious" in d["options"]["tones"]
        delete = next(h for h in d["tools"] if h["name"] == "delete_history")
        assert delete["confirm_of_series"] and delete["confirm"]
        r = c.put("/api/config", headers=ADMIN, json={"treatment": "Captain", "silence": "",
                                                      "sphere": {"color": "#ff8800", "style": "nebulosa"}})
        assert r.status_code == 200 and r.json()["values"]["treatment"] == "Captain"
        assert r.json()["values"]["sphere"] == {"color": "#ff8800", "style": "nebulosa"}
        assert "Captain" in c.post("/api/message", headers=ADMIN, json={"text": "hello"}).json()["text"]
        assert c.put("/api/config", headers=ADMIN, json={"tone": "fatal"}).status_code == 422
        assert c.get("/api/log?q=configuration", headers=ADMIN).json()["actions"]
        r = c.post("/api/config/reset", headers=ADMIN)
        assert r.json()["values"]["treatment"] == "Master" and r.json()["changed_in_panel"] == []
        assert c.put("/api/config", json={"tone": "humor"}).status_code == 401


def test_mode_query_does_not_change_config(tmp_path):
    with TestClient(create_app(do_config(tmp_path, claude_key="", mode="query"), dir_panel=tmp_path / "no")) as c:
        assert c.put("/api/config", headers=ADMIN, json={"tone": "humor"}).status_code == 403
