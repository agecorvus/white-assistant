"""API: token, rules without AI and action log."""

import json

import pytest
from fastapi.testclient import TestClient

from white.main import create_app
from white.log import hide_secrets
from white.rules import normalize

from .conftest import TOKEN, do_config

HEADER = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def client(tmp_path):
    # Without a Claude key: the tests never call the real API.
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        yield c


def test_health_without_token(client):
    assert client.get("/health").json() == {"ok": True}


@pytest.mark.parametrize("header", [{}, {"Authorization": "Bearer bad"}, {"Authorization": TOKEN}])
def test_api_requires_token(client, header):
    assert client.get("/api/status", headers=header).status_code == 401


def test_status_with_token(client):
    r = client.get("/api/status", headers=HEADER)
    assert r.status_code == 200
    assert r.json()["providers"]["claude"] is False
    assert r.json()["mode"] == "full"


def test_rule_of_spending_does_not_use_tokens(client):
    r = client.post("/api/message", headers=HEADER,
                     json={"text": "How much have I spent this month on Claude, Gemini and GPT?"})
    data = r.json()
    assert data["via"] == "rule:spending"
    assert data["tokens"] == 0
    assert data["text"].startswith("Boss, this month")


def test_message_unknown(client):
    r = client.post("/api/message", headers=HEADER, json={"text": "explain relativity"})
    assert r.json()["via"] == "without_ai"


def test_boot_remaining_registered(client, tmp_path):
    actions = client.get("/api/actions", headers=HEADER).json()
    assert actions[0]["parameters"]["mode"] == "full"
    assert actions[0]["action"] == "boot"
    line = (tmp_path / "logs" / "actions.jsonl").read_text().splitlines()[0]
    assert json.loads(line)["action"] == "boot"


def test_without_documentation_public(client):
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_hide_secrets():
    clean = hide_secrets({"host": "pc", "api_key": "x", "anidado": {"Password": "y"}})
    assert clean == {"host": "pc", "api_key": "***", "anidado": {"Password": "***"}}


def test_normalize():
    assert normalize("How much   have I spent?") == "how much have i spent"


def test_greeting_with_treatment_and_tone(tmp_path):
    cfg = do_config(tmp_path, treatment="Captain", tone="humor", claude_key="")
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        r = c.post("/api/message", headers=HEADER, json={"text": "Hello White"})
    assert r.json()["via"] == "rule:hello"
    assert "Captain" in r.json()["text"]


def test_invalid_tone_does_not_start(monkeypatch):
    from white import config

    monkeypatch.setenv("WHITE_TOKEN", "x" * 40)
    monkeypatch.setenv("WHITE_TONE", "sarcastic")
    with pytest.raises(config.ErrorConfig):
        config.load()


def test_log_queryable(client):
    client.post("/api/message", headers=HEADER, json={"text": "silence the alerts for 30 minutes"})
    client.post("/api/message", headers=HEADER, json={"text": "remove the reminder 999"})   # fails
    d = client.get("/api/log", headers=HEADER).json()
    actions = [a["action"] for a in d["actions"]]
    assert "silence_alerts" in actions and "remove_reminder" in actions
    assert d["errors_today"] >= 1 and set(d["spending"]) == {"claude", "gemini", "gpt"}
    assert isinstance(d["spending_days"], list)
    only = client.get("/api/log?errors=true", headers=HEADER).json()["actions"]
    assert only and all(not a["ok"] for a in only)
    wanted = client.get("/api/log?q=silence", headers=HEADER).json()["actions"]
    assert [a["action"] for a in wanted] == ["silence_alerts"]
    first = d["actions"][0]["id"]
    before = client.get(f"/api/log?before={first}", headers=HEADER).json()["actions"]
    assert all(a["id"] < first for a in before)
    assert client.get("/api/log").status_code == 401


def test_spending_by_day(tmp_path, db):
    from white.spending import ControlSpending
    g = ControlSpending(do_config(tmp_path), db)
    g.record("claude", "claude-opus-5-5", 1000, 100)
    g.record("claude", "claude-opus-5-5", 1000, 100)
    rows = g.by_day(30)
    assert len(rows) == 1 and rows[0]["calls"] == 2 and abs(rows[0]["cost_usd"] - 0.012) < 1e-9


def test_panel_without_cache_old(client):
    # After an update the browser cannot be left with old JS mixed with the new one.
    r = client.get("/")
    assert r.headers["cache-control"] == "no-cache"
    assert r.headers["content-security-policy"]


@pytest.mark.parametrize("phrase", ["summary of the day", "Bring me up to date", "give me the briefing", "what's on today?"])
def test_day_summary_without_ai(client, phrase):
    r = client.post("/api/message", headers=HEADER, json={"text": phrase}).json()
    assert r["via"] == "rule:summary_day"
    for title in ("Machines:", "Alerts:", "Reminders:", "Spending:"):
        assert title in r["text"]


def test_good_morning_brings_the_summary(client):
    r = client.post("/api/message", headers=HEADER, json={"text": "Good morning"}).json()
    assert r["via"] == "rule:good_morning"
    assert r["text"].startswith("Good morning, ") and "Machines:" in r["text"]


def test_voice_requires_token_and_without_model_da_503(client):
    assert client.post("/api/voice", json={"text": "hello"}).status_code == 401
    # There is no Piper model in the tests: the panel must be able to fall back to the browser
    # voice.
    assert client.post("/api/voice", headers=HEADER, json={"text": "hello"}).status_code == 503


def test_hear_requires_token_and_without_model_da_503(client):
    assert client.post("/api/hear", content=b"audio").status_code == 401
    assert client.post("/api/hear", headers=HEADER, content=b"audio").status_code == 503


def test_telegram_only_answers_its_chat(tmp_path):
    import threading
    from white.telegram import Telegram

    sent = []
    class FakeWhite:
        notifier = None
        def message(self, text, channel, **_):
            from white.core import Answer
            return Answer(f"eco:{text}", "rule:x")
        def all_of_the_alerts(self):
            return [{"machine": "TrueNAS", "message": "Disk at 95%", "level": "error"}]

    bot = Telegram(FakeWhite(), "t", "42", threading.Event())
    bot.send = lambda t, chat=None: sent.append((chat, t))
    bot.attend({"chat": {"id": 7}, "text": "turn everything off"})        # another chat: nothing
    assert sent == []
    bot.attend({"chat": {"id": 42}, "text": "hello"})
    assert sent == [(None, "eco:hello")]
    bot.alerts(); bot.alerts()                                      # the urgent one goes out only once
    assert [t for _, t in sent].count("🚨 TrueNAS: Disk at 95%") == 1
    without_id = Telegram(FakeWhite(), "t", "", threading.Event())
    without_id.send = lambda t, chat=None: sent.append((chat, t))
    without_id.attend({"chat": {"id": 9}, "text": "/start"})
    assert "9" in sent[-1][1] and sent[-1][0] == "9"


@pytest.mark.parametrize("phrase,parts", [
    ("I want a servo and a led", 2),
    ("put a led, a servo and an esp32", 3),
    ("get me a motor", 1),
])
def test_listing_of_parts_without_ai(client, phrase, parts):
    r = client.post("/api/message", headers=HEADER, json={"text": phrase}).json()
    assert r["tokens"] == 0
    assert len(r["data"].get("several", [r["data"]])) == parts


def test_flipper_piece_by_piece_without_ai(client):
    """"How a Flipper Zero is made piece by piece": the workshop gets several parts, 0 tokens."""
    for phrase in ("I want to see how a Flipper Zero is made piece by piece quickly", "build a flipper zero"):
        r = client.post("/api/message", json={"text": phrase}, headers=HEADER).json()
        assert r["via"] == "rule:flipper", phrase
        assert len(r["data"]["simulation"]["steps"]) >= 8
        assert all(p["text"] and p["part"] for p in r["data"]["simulation"]["steps"])


def test_ambiguous_part_in_a_list_uses_the_first(client):
    r = client.post("/api/message", json={"text": "put an esp32 and a temperature sensor"}, headers=HEADER).json()
    assert r["via"] == "rule:workshop_several"
    assert len(r["data"]["several"]) == 2


def test_open_tab_by_voice(client):
    for phrase in ("open the tasks tab", "switch to the settings tab", "go to the workshop"):
        r = client.post("/api/message", json={"text": phrase}, headers=HEADER).json()
        assert r["via"] == "rule:window", phrase


def test_simulate_assembly_generic_resolves_parts():
    from white.tools.assembly import simulate_assembly
    r = simulate_assembly(None, {"title": "Car", "steps": [
        {"part": "esp32", "text": "The brain."}, {"part": "un servo", "name": "the address", "text": "Rotates."},
        {"part": "xyzinexistente", "text": "nothing"}]})
    sim = r.data["simulation"]
    assert sim["title"] == "Car" and len(sim["steps"]) >= 2
    assert all(p["part"] and p["text"] for p in sim["steps"])


def test_simulate_assembly_accepts_parts_outside_the_catalog():
    from white.tools.assembly import simulate_assembly
    r = simulate_assembly(None, {"title": "Flipper", "steps": [
        {"part": "Flipper Zero", "text": "The main board."}, {"part": "esp32", "text": "The wifi module."}]})
    assert r.ok
    steps = r.data["simulation"]["steps"]
    assert len(steps) == 2 and steps[0]["part"] == "flipper_zero"
    r = simulate_assembly(None, {"title": "Nothing", "steps": []})
    assert not r.ok


def test_part_outside_the_catalog_becomes_a_generic_block():
    from white.tools.workshop import put_part
    r = put_part(None, {"part": "zorglub cuantico xq7"})
    assert r.ok and r.data.get("generic") and r.data["part"]


def test_generic_simulation_is_not_caught_by_part_or_guide_rules():
    from white.rules import is_simulation, normalize
    for phrase in ("build me a wheeled robot in simulation", "show me how a drone is assembled",
                  "I want to make a simulation of a car", "make me an assembly of a clock"):
        assert is_simulation(normalize(phrase)), phrase
    assert not is_simulation(normalize("put a led"))


def test_budget_accepts_parts_outside_the_catalog():
    from white.tools.assembly import budget_assembly
    r = budget_assembly(None, {"parts": ["zorglub cuantico xq7"]})
    assert r.ok and r.data["purchase"]


def test_security_header_allows_webassembly_but_not_eval():
    """Hand tracking and vision are WebAssembly: without this the camera features never start."""
    from white.main import HEADERS
    policy = HEADERS["Content-Security-Policy"]
    assert "script-src 'self' 'wasm-unsafe-eval';" in policy
    assert " 'unsafe-eval'" not in policy
