"""Spending control."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from white.config import Limits
from white.spending import ControlSpending

from .conftest import do_config


def test_cost_opus(cfg, db, clock):
    g = ControlSpending(cfg, db, clock)
    # 1 M in ($4) + 1 M out ($20)
    assert g.cost("claude-opus-5-5", 1_000_000, 1_000_000) == pytest.approx(24.0)


def test_model_unknown_account_how_the_more_expensive(cfg, db, clock):
    g = ControlSpending(cfg, db, clock)
    assert g.cost("model-odd", 1_000_000, 0) == pytest.approx(4.0)


def test_record_sum_day_and_month(cfg, db, clock):
    g = ControlSpending(cfg, db, clock)
    g.record("claude", "claude-haiku-5-5", 1_000_000, 0)  # 0,10 $
    g.record("claude", "claude-haiku-5-5", 1_000_000, 0)
    assert g.spent("claude", "day") == pytest.approx(0.20)
    assert g.spent("claude", "month") == pytest.approx(0.20)
    assert g.spent("gemini", "month") == 0


def test_new_day_resets_the_daily_but_not_the_monthly(cfg, db, clock):
    g = ControlSpending(cfg, db, clock)
    g.record("claude", "claude-sonnet-5-5", 100_000, 0)  # 0,20 $
    clock.now = datetime(2026, 12, 5, 9, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    assert g.spent("claude", "day") == 0
    assert g.spent("claude", "month") == pytest.approx(0.20)


def test_without_key_does_not_authorize(cfg, db, clock):
    g = ControlSpending(cfg, db, clock)
    a = g.authorize("gemini")
    assert not a.allowed
    assert "key" in a.reason


def test_trims_tokens_by_request(cfg, db, clock):
    g = ControlSpending(cfg, db, clock)
    assert g.authorize("claude", 100_000).max_tokens == 4000
    assert g.authorize("claude", 500).max_tokens == 500


def test_alert_at_80_percent_of_the_daily_limit(cfg, db, clock):
    g = ControlSpending(cfg, db, clock)
    g.record("claude", "claude-opus-5-5", 0, 42_000)  # 0,84 $ de 1 $
    a = g.authorize("claude")
    assert a.allowed
    assert "today" in a.alert


def test_blocks_when_the_daily_limit_is_exceeded(cfg, db, clock):
    g = ControlSpending(cfg, db, clock)
    g.record("claude", "claude-opus-5-5", 0, 50_000)  # 1,00 $
    a = g.authorize("claude")
    assert not a.allowed
    assert "Daily" in a.reason


def test_blocks_when_the_monthly_limit_is_exceeded(tmp_path, db, clock):
    cfg = do_config(
        tmp_path,
        limits={p: Limits(daily=100.0, monthly=2.0) for p in ("claude", "gemini", "gpt")},
    )
    g = ControlSpending(cfg, db, clock)
    g.record("claude", "claude-opus-5-5", 0, 100_000)  # 2,00 $
    a = g.authorize("claude")
    assert not a.allowed
    assert "Monthly" in a.reason


def test_summary_text(cfg, db, clock):
    g = ControlSpending(cfg, db, clock)
    g.record("claude", "claude-opus-5-5", 0, 50_000)
    text = g.summary_text()
    assert "Claude: 1.00 $ de 10.00 $" in text
    assert "Gemini: not configured" in text


def test_prices_extra(monkeypatch):
    from white import config

    monkeypatch.setenv("WHITE_TOKEN", "x" * 40)
    monkeypatch.setenv("PRICES_EXTRA", "gemini-x=0.5/1.5")
    c = config.load()
    assert c.prices["gemini-x"] == (0.5, 1.5)
    assert c.prices["claude-opus-5-5"] == (4.0, 20.0)


def test_token_short_does_not_start_up(monkeypatch):
    from white import config

    monkeypatch.setenv("WHITE_TOKEN", "short")
    with pytest.raises(config.ErrorConfig):
        config.load()


def test_alerts_at_80_and_lock_per_provider(tmp_path, db, clock):
    """Simulated use: at 80% it warns, at 100% it blocks, and each provider is separate."""
    cfg = do_config(tmp_path, claude_key="k", gemini_key="g")
    g = ControlSpending(cfg, db, clock)
    assert g.alerts() == []
    g.record("claude", "claude-opus-5-5", 0, 42_000)   # 0,84 $ de 1 $ → 80 %
    av = g.alerts()
    assert [a["machine"] for a in av] == ["IA Claude"] and "today" in av[0]["message"]
    g.record("claude", "claude-opus-5-5", 0, 10_000)   # goes over 100%
    av = g.alerts()
    assert av[0]["priority"] == "important" and not g.authorize("claude").allowed
    assert g.authorize("gemini").allowed                  # Gemini is still free


# ---------- Point 19: limits of the three AIs with simulated use ----------

def _cfg_three(tmp_path, **changes):
    base = dict(
        gemini_model="gemini-x", gemini_key="g-fake",
        gpt_model="gpt-x", gpt_key="o-fake",
        prices={"claude-opus-5-5": (4.0, 20.0), "gemini-x": (1.0, 20.0), "gpt-x": (1.0, 20.0)},
    )
    base.update(changes)
    return do_config(tmp_path, **base)


@pytest.mark.parametrize("prov,model", [
    ("claude", "claude-opus-5-5"), ("gemini", "gemini-x"), ("gpt", "gpt-x")])
def test_alert_at_80_percent_only_once(tmp_path, db, clock, prov, model):
    cfg = _cfg_three(tmp_path)
    alerts = []
    g = ControlSpending(cfg, db, clock, to_notify=alerts.append)
    assert g.authorize(prov).alert == ""
    g.record(prov, model, 0, 42_000)  # $0.84 of $1.00 per day
    a = g.authorize(prov)
    assert a.allowed and "today" in a.alert
    g.authorize(prov)
    g.authorize(prov)
    assert len(alerts) == 1 and prov in alerts[0]


def test_alert_returns_up_to_date_following(tmp_path, db, clock):
    cfg = _cfg_three(tmp_path)
    alerts = []
    g = ControlSpending(cfg, db, clock, to_notify=alerts.append)
    g.record("claude", "claude-opus-5-5", 0, 42_000)
    g.authorize("claude")
    clock.now = clock.now.replace(day=clock.now.day + 1)
    g.record("claude", "claude-opus-5-5", 0, 42_000)
    g.authorize("claude")
    assert len(alerts) == 2


@pytest.mark.parametrize("prov,model", [
    ("claude", "claude-opus-5-5"), ("gemini", "gemini-x"), ("gpt", "gpt-x")])
def test_lock_at_100_percent(tmp_path, db, clock, prov, model):
    cfg = _cfg_three(tmp_path)
    g = ControlSpending(cfg, db, clock)
    g.record(prov, model, 0, 50_000)  # $1.00 = the daily limit
    a = g.authorize(prov)
    assert not a.allowed and "Daily" in a.reason
    assert a.alternative in ("gemini", "rules")


def test_alternative_is_gemini_if_free(tmp_path, db, clock):
    g = ControlSpending(_cfg_three(tmp_path), db, clock)
    g.record("claude", "claude-opus-5-5", 0, 50_000)
    assert g.authorize("claude").alternative == "gemini"


def test_alternative_is_rules_if_gemini_is_exhausted_too(tmp_path, db, clock):
    g = ControlSpending(_cfg_three(tmp_path), db, clock)
    g.record("claude", "claude-opus-5-5", 0, 50_000)
    g.record("gemini", "gemini-x", 0, 50_000)
    assert g.authorize("claude").alternative == "rules"
    assert g.authorize("gemini").alternative == "rules"


def test_alternative_is_rules_without_gemini(cfg, db, clock):
    g = ControlSpending(cfg, db, clock)
    g.record("claude", "claude-opus-5-5", 0, 50_000)
    assert g.authorize("claude").alternative == "rules"


def test_gpt_without_key_is_blocked_with_a_clear_reason(cfg, db, clock):
    a = ControlSpending(cfg, db, clock).authorize("gpt")
    assert not a.allowed
    assert "not configured" in a.reason


def test_failure_to_notify_does_not_break_authorization(tmp_path, db, clock):
    def broken(text):
        raise RuntimeError("Telegram down")

    g = ControlSpending(_cfg_three(tmp_path), db, clock, to_notify=broken)
    g.record("claude", "claude-opus-5-5", 0, 42_000)
    assert g.authorize("claude").allowed
