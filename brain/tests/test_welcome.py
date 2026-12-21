"""Welcome mode (robustness)."""

from fastapi.testclient import TestClient

from white import welcome
from white.main import create_app

from .conftest import TOKEN, do_config
from .test_tools import do_white

ADMIN = {"Authorization": f"Bearer {TOKEN}"}


def test_with_nothing_the_next_step_is_the_key(tmp_path, db):
    j = do_white(tmp_path, db)
    steps = welcome.check(j)
    states = {p["name"]: p["status"] for p in steps}
    assert states["AI (Claude)"] == "missing" and states["Panel and token"] == "ok"
    assert states["Voice"] == "later"
    assert "put_key.sh" in welcome.following(steps)["following"]


def test_continues_with_a_key(tmp_path, db):
    j = do_white(tmp_path, db)
    object.__setattr__(j.cfg, "claude_key", "x")   # as if there were a key
    steps = welcome.check(j)
    assert {p["name"]: p["status"] for p in steps}["AI (Claude)"] == "ok"
    assert welcome.following(steps)["name"] == "Memory (Obsidian)"


def test_by_chat_without_ai(tmp_path, db):
    j = do_white(tmp_path, db)
    r = j.message("what am I missing?", "panel")
    assert r.via == "rule:welcome" and r.tokens == 0
    assert "✗ AI (Claude)" in r.text and "Next step:" in r.text


def test_api_first_time(tmp_path):
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        d = c.get("/api/welcome", headers=ADMIN).json()
        assert d["first_time"] is True and d["following"]["name"] == "AI (Claude)"
        assert c.post("/api/welcome/view", headers=ADMIN).json() == {"ok": True}
        assert c.get("/api/welcome", headers=ADMIN).json()["first_time"] is False
        assert c.get("/api/welcome").status_code == 401
