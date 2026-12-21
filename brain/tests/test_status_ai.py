"""Failures of the Claude API: White is never left speechless."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from white.conversation import Conversation
from white.ai_status import WAIT_MAXIMUM_S, StatusAI, classify
from white.spending import ControlSpending
from white.core import White
from white.orchestrator import Orchestrator
from white.pending_items import PendingItems
from white.log import LogActions

from .conftest import do_config
from .test_orchestrator import ClaudeFake, answer, text, usage

ZONE = "Europe/Madrid"


# Exceptions with the same names as the SDK's (classify looks at the name and the code).
class APIError(Exception):
    pass


class APIConnectionError(APIError):
    pass


class APITimeoutError(APIConnectionError):
    pass


class APIStatusError(APIError):
    def __init__(self, code):
        super().__init__(f"error {code}")
        self.status_code = code


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 5, 18, 0, tzinfo=ZoneInfo(ZONE))

    def __call__(self):
        return self.now

    def pass_on(self, seconds):
        self.now += timedelta(seconds=seconds)


def mount(tmp_path, db, answers, clock=None, orchestrator_broken=False):
    cfg = do_config(tmp_path)
    spending = ControlSpending(cfg, db)
    fake = ClaudeFake(answers)
    status = StatusAI(db, ZONE, clock or Clock())
    orq = Orchestrator(cfg, spending, fake, status)
    if orchestrator_broken:
        orq.reply = lambda *a, **k: 1 / 0
    j = White(cfg, spending, LogActions(db, tmp_path / "a.jsonl"),
               PendingItems(db, cfg.zone_hourly, 10), Conversation(db, cfg.zone_hourly), orq)
    return j, fake, status


def test_classify():
    assert classify(APIConnectionError())[1] is True
    assert "internet" in classify(APIConnectionError())[0]
    assert "too long" in classify(APITimeoutError())[0]
    assert classify(APIStatusError(429)) == ("Claude is asking me to wait (too many requests)", True)
    assert classify(APIStatusError(529))[1] is True
    assert classify(APIStatusError(503))[1] is True
    assert "key" in classify(APIStatusError(401))[0]
    assert classify(APIStatusError(400))[1] is False   # our mistake, not an outage
    assert classify(ValueError("x"))[1] is False


def test_classify_with_the_real_sdk_exceptions():
    import anthropic
    import httpx
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    assert classify(anthropic.APIConnectionError(request=request))[1] is True
    resp = httpx.Response(529, request=request)
    assert classify(anthropic.InternalServerError("saturado", response=resp, body=None))[1] is True


def test_without_connection_answers_light_shade_and_warns(tmp_path, db):
    j, fake, status = mount(tmp_path, db, [APIConnectionError()])
    r = j.message("explain something that needs AI", "panel")
    assert r.via == "without_ai"
    assert "internet" in r.text and "30 s" in r.text and "Simple orders" in r.text
    alerts = j.all_of_the_alerts()
    assert any(a["machine"] == "white · AI" and a["priority"] == "important" for a in alerts)
    assert j.log.latest()[0]["action"] == "failure_ai"


def test_growing_wait_without_hammering(tmp_path, db):
    clock = Clock()
    j, fake, status = mount(tmp_path, db, [APIStatusError(529), APIStatusError(529),
                                             answer([text("I'm back.")], "end_turn")], clock)
    j.message("question one", "panel")
    assert status.wait_for_s() == 30
    # During the wait the API is not called: immediate answer.
    r = j.message("question two", "panel")
    assert len(fake.calls) == 1 and r.via == "without_ai"
    clock.pass_on(31)
    j.message("question three", "panel")
    assert len(fake.calls) == 2 and status.wait_for_s() == 60   # se dobla
    clock.pass_on(61)
    r = j.message("question four", "panel")
    assert r.via == "claude" and r.text.startswith("(The AI works again.)")
    assert status.down() is None and j.all_of_the_alerts() == []


def test_wait_has_cap(db):
    clock = Clock()
    status = StatusAI(db, ZONE, clock)
    for _ in range(20):
        wait = status.failure("down")
    assert wait == WAIT_MAXIMUM_S


def test_the_rules_keep_working_with_the_ai_down(tmp_path, db):
    j, fake, status = mount(tmp_path, db, [APIConnectionError()])
    j.message("something that needs AI", "panel")
    r = j.message("how much have I spent this month?", "panel")
    assert r.via.startswith("rule:")


def test_failure_halfway_says_what_was_done(tmp_path, db):
    j, fake, status = mount(tmp_path, db, [
        answer([usage("u1", "date_time")], "tool_use"),
        APITimeoutError(),
    ])
    r = j.message("check the time and then more things", "panel")
    assert "already done: dat" in r.text and "without repeating" in r.text


def test_error_400_does_not_open_the_breaker(tmp_path, db):
    j, fake, status = mount(tmp_path, db, [APIStatusError(400)])
    r = j.message("something with AI", "panel")
    assert "rejected" in r.text and status.down() is None


def test_internal_failure_does_not_leave_white_mute(tmp_path, db):
    j, _, _ = mount(tmp_path, db, [], orchestrator_broken=True)
    r = j.message("something with AI", "panel")
    assert r.via == "error" and "ZeroDivisionError" in r.text
    assert j.log.latest()[0]["action"] == "failure_internal"


def test_alert_of_limit_of_spending(tmp_path, db):
    from white.config import Limits
    cfg = do_config(tmp_path, limits={p: Limits(daily=0.0, monthly=10) for p in ("claude", "gemini", "gpt")})
    spending = ControlSpending(cfg, db)
    j = White(cfg, spending, LogActions(db, tmp_path / "a.jsonl"),
               PendingItems(db, cfg.zone_hourly, 10), Conversation(db, cfg.zone_hourly),
               Orchestrator(cfg, spending, ClaudeFake([]), StatusAI(db, ZONE)))
    assert any("Daily limit" in a["message"] for a in j.all_of_the_alerts())
