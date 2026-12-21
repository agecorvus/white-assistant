"""Shared test utilities."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from white.config import PRICES_BY_DEFAULT, Config, Limits
from white.db import BaseData

TOKEN = "t" * 40


def do_config(tmp_path, **changes) -> Config:
    base = dict(
        token=TOKEN,
        dir_data=tmp_path,
        zone_hourly="Europe/Madrid",
        treatment="Boss",
        tone="serious",
        claude_model="claude-opus-5-5",
        claude_key="key-fake",
        gemini_model="",
        gemini_key="",
        gpt_model="",
        gpt_key="",
        claude_effort="low",
        claude_fallback=True,
        machines={},
        pc_mac="aa:bb:cc:dd:ee:ff",
        url_panel="http://192.168.1.10:8700",
        mode="full",
        minutes_pending=10,
        limit_tokens_request=4000,
        alert_percent=80.0,
        limits={p: Limits(daily=1.0, monthly=10.0) for p in ("claude", "gemini", "gpt")},
        prices=dict(PRICES_BY_DEFAULT),
        trial_first_time=False,  # enabled in test_premiere.py
        ai_mode="powerful",  # the older tests count on Opus; the choice is covered in test_choice_ai.py
    )
    base.update(changes)
    return Config(**base)


class ClockFixed:
    """Clock that can be moved by hand."""

    def __init__(self, now: datetime):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def cfg(tmp_path):
    return do_config(tmp_path)


@pytest.fixture
def db(tmp_path):
    base = BaseData(tmp_path / "trial.sqlite3")
    yield base
    base.close()


@pytest.fixture
def clock():
    return ClockFixed(datetime(2026, 12, 4, 12, 0, tzinfo=ZoneInfo("Europe/Madrid")))
