"""Shared test utilities."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from white.config import PRICES_BY_DEFAULT, Config, Limits
from white.db import BaseData
from white.fleet import Fleet
from white.main import create_app

TOKEN = "t" * 40

# The fleet: its shared token, the two ways to authenticate and what an agent reports.
TOKEN_COMMON = "a" * 40
PANEL = {"Authorization": f"Bearer {TOKEN}"}
COMMON = {"Authorization": f"Bearer {TOKEN_COMMON}"}
LOG = {"system": "Debian 12", "version": "2",
            "capacities": ["service_status", "disk_space", "restart_service", "terminal"]}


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


@pytest.fixture
def fleet(db, clock):
    return Fleet(db, "Europe/Madrid", clock, wait_result=0)


def with_token(fleet, machine="pihole"):
    fleet.record(machine, LOG, "192.168.1.20")
    return fleet.new_token(machine)


@pytest.fixture
def fleet_client(tmp_path):
    cfg = do_config(tmp_path, agent_token=TOKEN_COMMON, machines={"pihole": ("192.168.1.20", (22,))})
    with TestClient(create_app(cfg, dir_panel=tmp_path)) as c:
        c.app.state.white.fleet.wait_result = 0
        yield c
