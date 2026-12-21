"""Control of long tasks: note the step it stopped at and resume (robustness)."""

from white.config import Limits

from .test_status_ai import APIConnectionError, Clock, mount
from .test_orchestrator import answer, text, usage


def test_cut_half_done_remaining_noted(tmp_path, db):
    j, fake, _ = mount(tmp_path, db, [
        answer([usage("u1", "date_time")], "tool_use"),
        APIConnectionError(),
    ])
    r = j.message("check the time and prepare a summary", "panel")
    assert "resume" in r.text
    t = j.long_tasks.interrupted()
    assert t["text"] == "check the time and prepare a summary"
    assert [p["tool"] for p in t["steps"]] == ["date_time"] and "internet" in t["reason"]
    assert any(a["machine"] == "white · tasks" for a in j.all_of_the_alerts())


def test_what_stayed_half_done_without_ai(tmp_path, db):
    j, fake, _ = mount(tmp_path, db, [answer([usage("u1", "date_time")], "tool_use"), APIConnectionError()])
    j.message("check the time and prepare a summary", "panel")
    r = j.message("what was left halfway?", "panel")
    assert r.via == "rule:half_done" and "1. date_time" in r.text
    assert len(fake.calls) == 2   # spent no AI


def test_resume_does_not_repeat_what_is_done(tmp_path, db):
    clock = Clock()
    j, fake, status = mount(tmp_path, db, [
        answer([usage("u1", "date_time")], "tool_use"),
        APIConnectionError(),
        answer([text("Summary done with the time it already had.")], "end_turn"),
    ], clock)
    j.message("check the time and prepare a summary", "panel")
    clock.pass_on(60)   # the breaker wait goes by
    r = j.message("resume", "panel")
    assert r.via == "claude" and "Summary done" in r.text
    requested = fake.calls[-1]["messages"][-1]["content"][0]["text"]
    assert "NOT repeat" in requested and "date_time" in requested and "prepare a summary" in requested
    assert j.long_tasks.interrupted() is None   # already finished
    assert not any(a["machine"] == "white · tasks" for a in j.all_of_the_alerts())


def test_resume_with_the_ai_still_down(tmp_path, db):
    j, fake, _ = mount(tmp_path, db, [answer([usage("u1", "date_time")], "tool_use"), APIConnectionError()])
    j.message("check the time and prepare a summary", "panel")
    r = j.message("continue with the previous task", "panel")
    assert r.via == "without_ai" and "try again" in r.text
    assert j.long_tasks.interrupted() is not None


def test_forget_the_previous_task(tmp_path, db):
    j, _, _ = mount(tmp_path, db, [answer([usage("u1", "date_time")], "tool_use"), APIConnectionError()])
    j.message("check the time and prepare a summary", "panel")
    assert "Forgotten" in j.message("forget the previous task", "panel").text
    assert j.long_tasks.interrupted() is None
    assert "nothing unfinished" in j.message("resume", "panel").text


def test_spending_limit_halfway(tmp_path, db):
    j, fake, _ = mount(tmp_path, db, [answer([usage("u1", "date_time")], "tool_use", input=300_000)])
    j.cfg.limits["claude"] = Limits(daily=0.5, monthly=10)
    r = j.message("check the time and prepare a summary", "panel")
    assert "Daily limit" in r.text and "resume" in r.text
    assert j.long_tasks.interrupted()["reason"].startswith("Daily limit")


def test_finished_command_is_not_left_halfway(tmp_path, db):
    j, _, _ = mount(tmp_path, db, [answer([usage("u1", "date_time")], "tool_use"),
                                    answer([text("It is six o'clock.")], "end_turn")])
    j.message("I need to know the exact time and something else", "panel")
    assert j.long_tasks.interrupted() is None
