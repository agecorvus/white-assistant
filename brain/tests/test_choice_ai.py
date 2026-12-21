"""Which AI answers each question (choice_ai.py) and what it costs with the cache."""

import pytest

from white.ai_choice import choose, is_hard, remove_prefix
from white.spending import ControlSpending

from .conftest import do_config
from .test_orchestrator import mount, answer, text, usage


@pytest.mark.parametrize("phrase", [
    "put an arduino in the workshop", "what's the weather like?", "find the led", "Arduino UNO REV3 SMD put it in the 3D",
])
def test_ordinary_goes_to_the_fast_model(phrase):
    e = choose(phrase)
    assert e.level == "quick" and e.model == "claude-haiku-5-5" and e.reason == "auto: simple"


@pytest.mark.parametrize("phrase", [
    "explain why the 5 V regulator heats up when I connect the servo",
    "compare the ESP32 with the Uno for a home automation project with wifi",
    "program a traffic light with three leds", "register the part HC-SR04 with its pinout",
    "x" * 300,
])
def test_hard_goes_to_the_medium_model(phrase):
    assert is_hard(phrase)
    assert choose(phrase).level == "medium"


@pytest.mark.parametrize("phrase", [
    "why don't you spend tokens", "why is the sky blue?", "explain I2C", "compare batteries",
])
def test_short_why_is_not_enough_for_the_medium(phrase):
    assert not is_hard(phrase) and choose(phrase).level == "quick"


def test_the_powerful_model_only_on_request():
    assert all(choose(f).level != "powerful" for f in ("design a whole robot", "hello", "y" * 900))
    assert choose("hello", requested="powerful").model == "claude-opus-5-5"
    assert choose("hello", mode="powerful").reason == "panel setting"


@pytest.mark.parametrize("phrase,clean,level", [
    ("with opus: what is ZFS?", "what is ZFS?", "powerful"),
    ("White, use the fast one, put a led", "put a led", "quick"),
    ("with Sonnet explain I2C", "explain I2C", "medium"),
    ("think hard: design the alarm", "design the alarm", "powerful"),
    ("use the powerful AI: compare batteries", "compare batteries", "powerful"),
    ("put a led", "put a led", None),
    ("with the red led", "with the red led", None),
])
def test_prefixes(phrase, clean, level):
    assert remove_prefix(phrase) == (clean, level)


def test_command_of_force():
    # message > chat selector > panel setting > auto
    assert choose("hello", mode="medium", requested="quick", in_message="powerful").level == "powerful"
    assert choose("hello", mode="medium", requested="quick").level == "quick"
    assert choose("hello", mode="powerful", requested="auto").level == "quick"  # "Auto" chosen by hand wins
    assert choose("hello", mode="powerful", model_powerful="claude-fable-5-2").model == "claude-fable-5-2"


def test_family_cannot_use_the_powerful_model():
    assert choose("hello", requested="powerful", role="family").level == "quick"
    assert choose("hello", mode="powerful", role="family").level == "quick"


def test_cost_with_cache(tmp_path, db):
    g = ControlSpending(do_config(tmp_path), db)
    # Opus: 8,000 in, 7,800 read from cache (at 5%) -> 200×4 + 7800×0.2 = 2,360 µ$ (+ output 50×20)
    assert g.cost("claude-opus-5-5", 8000, 50, cache_seen_ids=7800) == pytest.approx(0.00336)
    # Without the cache it would cost $0.033: ten times more.
    assert g.cost("claude-opus-5-5", 8000, 50) == pytest.approx(0.033)
    # Writing to the cache: 1.25 times, once.
    assert g.cost("claude-haiku-5-5", 8000, 0, cache_written=8000) == pytest.approx(0.001)


def test_auto_uses_haiku_without_fallback_and_points_model(tmp_path, db):
    j, fake = mount(tmp_path, db, [answer([text("Fact.")], "end_turn")], ai_mode="auto")
    r = j.message("tell me something curious about octopuses", "panel")
    ll = fake.calls[0]
    assert ll["model"] == "claude-haiku-5-5"
    assert "betas" not in ll  # Haiku has no retry on another model
    assert r.data["ai"]["level"] == "quick"
    with db.cursor() as cur:
        f = cur.execute("SELECT model, reason, cost_usd FROM usage_api").fetchone()
    assert f["model"] == "claude-haiku-5-5" and f["reason"].startswith("quick (auto: simple): tell me something curious")
    assert f["cost_usd"] == pytest.approx((1000 * 0.10 + 100 * 0.50) / 1e6)


def test_prefix_and_selector_arrive_to_model(tmp_path, db):
    j, fake = mount(tmp_path, db, [answer([text("a")], "end_turn"), answer([text("b")], "end_turn")],
                      ai_mode="auto")
    j.message("with opus: tell me a joke", "panel")
    assert fake.calls[0]["model"] == "claude-opus-5-5"
    assert fake.calls[0]["messages"][-1]["content"][0]["text"] == "tell me a joke"
    j.message("tell me another", "panel", ai="medium")
    assert fake.calls[1]["model"] == "claude-sonnet-5-5"


def test_prefix_does_not_break_the_rules(tmp_path, db):
    j, fake = mount(tmp_path, db, [], ai_mode="auto")
    r = j.message("with opus: hello", "panel")
    assert r.via.startswith("rule:") and fake.calls == []


def test_tool_round_carries_cache_in_the_result(tmp_path, db):
    j, fake = mount(tmp_path, db, [
        answer([usage("u1", "date_time")], "tool_use"),
        answer([text("It is twelve.")], "end_turn"),
    ], ai_mode="auto")
    j.message("I need to know the exact time please and something else", "panel")
    last = fake.calls[1]["messages"][-1]["content"][-1]
    assert last["type"] == "tool_result" and last["cache_control"] == {"type": "ephemeral"}
    # The first turn no longer carries the cache point (4 per request at most).
    first = fake.calls[1]["messages"][0]["content"]
    assert isinstance(first, str)


def test_setting_ai_in_the_panel(tmp_path, db):
    j, fake = mount(tmp_path, db, [answer([text("ok")], "end_turn")], ai_mode="auto")
    j.settings.save({"ai": "medium"}, j.tools)
    j.refresh_settings()
    j.message("tell me something", "panel")
    assert fake.calls[0]["model"] == "claude-sonnet-5-5"


def test_latest_calls_purpose_the_log(tmp_path, db):
    g = ControlSpending(do_config(tmp_path), db)
    g.record("claude", "claude-haiku-5-5", 8000, 50, "fast (auto: simple): hello", cache_seen_ids=7800)
    g.record("claude", "claude-opus-5-5", 1000, 10, "powerful (asked for in the message): x")
    u = g.latest(5)
    assert [x["model"] for x in u] == ["claude-opus-5-5", "claude-haiku-5-5"]
    assert u[1]["reason"].endswith(": hello") and u[1]["cost_usd"] < 0.0003
