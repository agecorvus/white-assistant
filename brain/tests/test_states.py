"""White's states: idle, off with confirmation, persistence, undo, voice and Telegram."""

import json

import pytest
from fastapi.testclient import TestClient

from white.states import OFF, ON, IDLE, States
from white.main import create_app
from white import telegram

from .conftest import TOKEN, do_config

CAB = {"Authorization": f"Bearer {TOKEN}"}


def msg(c, text):
    return c.post("/api/message", headers=CAB, json={"text": text}).json()


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        yield c


def test_starts_up_on_and_persists(tmp_path):
    e = States(tmp_path)
    assert e.status() == ON and not e.silence()
    assert e.put(IDLE, "age", "panel") == ON
    assert e.silence()
    # A restart recovers the state saved on disk.
    assert States(tmp_path).status() == IDLE
    assert json.loads((tmp_path / "status_white.json").read_text())["status"] == IDLE


def test_unknown_status_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        States(tmp_path).put("dormido")


def test_file_broken_returns_on(tmp_path):
    (tmp_path / "status_white.json").write_text("{not json")
    assert States(tmp_path).status() == ON


@pytest.mark.parametrize("phrase,status", [
    ("White, night mode", IDLE), ("idle mode", IDLE), ("go to sleep", IDLE),
    ("White, wake up", ON), ("turn yourself on", ON),
])
def test_rules_change_all_status_without_ai(client, phrase, status):
    client.post("/api/white/status", headers=CAB, json={"status": "idle" if status == ON else "on"})
    r = msg(client, phrase)
    assert r["tokens"] == 0 and r["via"].startswith("rule")
    assert client.get("/api/white/status", headers=CAB).json()["status"] == status


def test_turn_off_asks_confirmation(client):
    r = msg(client, "White, turn yourself off")
    assert r.get("pending") or r.get("pending_id") or "confirm" in r["text"].lower()
    # Not switched off yet.
    assert client.get("/api/white/status", headers=CAB).json()["status"] == ON
    pend = client.get("/api/pending_items", headers=CAB).json()
    assert pend
    client.post(f"/api/pending_items/{pend[0]['id']}/confirm", headers=CAB)
    assert client.get("/api/white/status", headers=CAB).json()["status"] == OFF


def test_each_change_remaining_in_the_log(client):
    msg(client, "night mode")
    actions = client.get("/api/actions", headers=CAB).json()
    assert any(a["action"] == "change_status" for a in actions)


def test_undo_returns_to_status_prior(client):
    msg(client, "night mode")
    assert client.get("/api/white/status", headers=CAB).json()["status"] == IDLE
    j = client.app.state.white
    j.run("undo_last", {}, "age", "panel")
    assert client.get("/api/white/status", headers=CAB).json()["status"] == ON


def test_in_idle_the_voice_hushes(client):
    msg(client, "night mode")
    assert client.post("/api/voice", headers=CAB, json={"text": "hello"}).status_code == 503
    # Hearing, yes: needed to understand "White, wake up" (no model in the tests gives 503 for that,
    # not for idle).
    r = client.post("/api/hear", headers=CAB, content=b"x")
    assert "idle" not in r.text


def test_status_invalid_in_the_api(client):
    assert client.post("/api/white/status", headers=CAB, json={"status": "zzz"}).status_code == 422


def test_telegram_in_idle_only_alerts_serious_and_without_sound(monkeypatch):
    sent = []

    class Fake:
        chat = "1"

        def send(self, text, chat=None, quiet=False):
            sent.append((text, quiet))

    monkeypatch.setattr(telegram, "BOT", Fake())
    telegram.notify("normal", severe=False, silence=True)
    telegram.notify("severe", severe=True, silence=True)
    telegram.notify("day", severe=False, silence=False)
    assert sent == [("severe", True), ("day", False)]
