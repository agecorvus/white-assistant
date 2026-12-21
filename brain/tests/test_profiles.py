"""Profiles: only the administrator gives important orders (robustness)."""

import pytest
from fastapi.testclient import TestClient

from white.main import create_app
from white.profiles import ErrorProfiles, read_family, level_of, can

from .conftest import TOKEN, do_config
from .test_tools import do_white

TOKEN_ANA = "a" * 32 + "na"
ADMIN = {"Authorization": f"Bearer {TOKEN}"}
ANA = {"Authorization": f"Bearer {TOKEN_ANA}"}


def test_read_family():
    assert read_family("Ana:" + TOKEN_ANA, set()) == {TOKEN_ANA: "ana"}
    assert read_family("", set()) == {}
    for wrong in ["ana:short", "user:" + "x" * 40, "ana:" + TOKEN_ANA + ",ana:" + "y" * 40,
                 "a b:" + "z" * 40]:
        with pytest.raises(ErrorProfiles):
            read_family(wrong, set())
    with pytest.raises(ErrorProfiles):
        read_family("ana:" + TOKEN, {TOKEN})   # cannot reuse the administrator's token


def test_levels_by_default():
    from white.tools import load_all_of
    h = load_all_of()
    assert level_of(h["date_time"]) == "query" and level_of(h["delete_history"]) == "admin"
    assert can("family", h["date_time"]) and not can("family", h["turn_on_pc"])
    assert can("admin", h["turn_on_pc"])


def test_family_cannot_use_control_tools(tmp_path, db):
    j = do_white(tmp_path, db, family={TOKEN_ANA: "ana"})
    res, pend = j.run("turn_on_pc", {}, "ana", "panel")
    assert not res.ok and pend is None and "administrator" in res.text
    assert j.log.latest()[0]["action"] == "denied"
    res, _ = j.run("date_time", {}, "ana", "panel")
    assert res.ok
    assert "turn_on_pc" not in [h.name for h in j.available("family")]


def test_family_cannot_confirm_for_the_administrator(tmp_path, db):
    j = do_white(tmp_path, db, family={TOKEN_ANA: "ana"})
    j.conversation.note("user", "hello", "panel")
    j.run("delete_history", {}, "user", "panel")
    r = j.message("yes", "panel", "ana")
    assert "administrator" in r.text
    assert len(j.pending_items.open_ones()) == 1   # still waiting for the administrator's "yes"
    assert "administrator" in j.message("no", "panel", "ana").text
    assert "administrator" in j.message("undo the last thing", "panel", "ana").text
    assert "administrator" in j.message("resume", "panel", "ana").text


def test_api_family_only_can_speak(tmp_path):
    cfg = do_config(tmp_path, claude_key="", family={TOKEN_ANA: "ana"})
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        r = c.post("/api/message", headers=ANA, json={"text": "how much have I spent this month?"})
        assert r.status_code == 200 and r.json()["via"] == "rule:spending"
        assert c.get("/api/status", headers=ANA).status_code == 401
        assert c.get("/api/actions", headers=ANA).status_code == 401
        assert c.post("/api/pending_items/1/confirm", headers=ANA).status_code == 401
        r = c.post("/api/message", headers=ANA, json={"text": "silence the alerts for 2 hours"})
        assert "administrator" in r.json()["text"]
        r = c.post("/api/message", headers=ADMIN, json={"text": "silence the alerts for 2 hours"})
        assert "silence" in r.json()["text"]
