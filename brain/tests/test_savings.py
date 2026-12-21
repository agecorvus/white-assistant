"""Token savings: when the list of tools is sent to the AI."""

from white.savings import is_followup, module_util, needs_tools


def test_chat_does_not_need_tools():
    assert not needs_tools("explain what a black hole is")


def test_home_commands_do_need_tools():
    assert needs_tools("open the workshop")
    assert needs_tools("turn off the computer")
    assert needs_tools("wake me up at 7")


def test_loose_hour_is_a_command():
    assert needs_tools("tomorrow 7:15")
    assert needs_tools("in 10 minutes")


def test_resume_always_with_tools():
    assert needs_tools("vale", resume=True)


def test_tracking_short_after_question():
    assert is_followup("the second one", "Which one do you prefer?")
    assert needs_tools("yes, that one", prior="Shall I save it?")


def test_long_follow_up_or_without_context_does_not_count():
    assert not is_followup("yes", "")
    assert not is_followup("a fairly long sentence that is no longer a short follow-up at all", "Which one?")


def test_useful_module_by_topic():
    assert module_util("white.tools.workshop", "build a flipper")
    assert not module_util("white.tools.workshop", "how was your day")
    assert module_util("white.tools.other", "whatever")  # no topic: always
