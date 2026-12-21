"""Rules and tool of the desktop app (apps/desktop)."""

import pytest

from tests.test_tools import do_white


@pytest.mark.parametrize("text,view,section", [
    ("White, open the 3D workshop", "workshop", ""),
    ("open the workshop on the other monitor", "workshop", ""),
    ("show me the tasks", "asistente", "tasks"),
    ("show me the log", "log", ""),
    ("open the settings on the other screen", "settings", ""),
])
def test_open_views_without_tokens(tmp_path, db, text, view, section):
    j = do_white(tmp_path, db)
    # By voice, "workshop" opens the panel on the PC (rule open_workshop_pc); the desktop app, by
    # text.
    channel = "api" if view == "workshop" else "voice"
    r = j.message(text, channel)
    assert r.via == "rule:window" and r.tokens == 0
    v = r.data["window"]
    assert v["view"] == view and v["section"] == section and v["monitor"] == "free"


def test_open_app_by_name(tmp_path, db):
    j = do_white(tmp_path, db)
    r = j.message("open the cameras app", "voice")
    assert r.via == "rule:window_app" and r.data["window"]["app"] == "cameras"


@pytest.mark.parametrize("text,chunk", [
    ("Fine, and you?", "Very well"),
    ("very well thanks", "Glad to hear"),
    ("so so", "sorry"),
])
def test_answers_the_greeting(tmp_path, db, text, chunk):
    j = do_white(tmp_path, db)
    r = j.message(text, "voice")
    assert r.via == "rule:mood" and chunk in r.text and r.tokens == 0


def test_does_not_steal_commands_of_other_rules(tmp_path, db):
    j = do_white(tmp_path, db)
    assert j.message("White, open the panel", "voice").via == "rule:open_workshop_pc"
    assert j.message("open the project robot", "voice").via != "rule:window"


def test_unknown_view_opens_nothing():
    from white.tools.desktop import open_window
    r = open_window(None, {"what": "kitchen"})
    assert not r.ok and "window" not in r.data


def test_free_pc_without_trial_previous():
    from white.fleet import ACTIONS, MACHINE_FREE, FREE_PC
    # Authorised by the user: only these actions and only on their PC.
    assert MACHINE_FREE == "PC"
    assert {"install_package", "update_app", "open_app"} <= FREE_PC
    assert not FREE_PC & {"turn_off_machine", "restart_machine", "suspend_machine", "uninstall_package", "terminal"}
    assert all(a in ACTIONS for a in FREE_PC)


def test_voice_command_leaves_silently():
    from types import SimpleNamespace as N
    from white.core import _mute
    ok = N(text="Done.", via="rule:open_workshop_pc", pending_items=[])
    _mute(ok, "voice")
    assert ok.text == ""
    cam = N(text="Camera on. You have it in the panel, with the indicator in sight.",
            via="rule:camera_turn_on", pending_items=[])
    _mute(cam, "voice")
    assert cam.text == ""
    bad = N(text="I could not open the workshop.", via="rule:open_workshop_pc", pending_items=[])
    _mute(bad, "voice")
    assert bad.text
    asks = N(text="Done.", via="rule:open_workshop_pc", pending_items=[3])
    _mute(asks, "voice")
    assert asks.text == "Done."
    stamp = N(text="[silence]", via="gemini", pending_items=[])
    _mute(stamp, "voice")
    assert stamp.text == ""
    other = N(text="[silence]", via="gemini", pending_items=[])
    _mute(other, "panel")
    assert other.text == "Done."


def test_camera_phrases_match_their_rule():
    """The usual ways of asking for the camera are solved by a rule (0 tokens)."""
    import re
    from white import rules
    cases = {
        "turn on my camera": "camera_turn_on", "show me the camera": "camera_turn_on",
        "i want to see my face": "camera_turn_on", "show me myself": "camera_turn_on",
        "close the camera": "camera_turn_off", "make the camera bigger": "camera_size",
    }
    for phrase, expected in cases.items():
        t = re.sub(r"^((hey|ok) )?white ", "", rules.normalize(phrase))
        names = [r.name for r in rules.RULES if r.pattern.search(t)]
        assert expected in names, (phrase, names)
    t = rules.normalize("i want to see")
    assert not [r for r in rules.RULES if r.name == "camera_turn_on" and r.pattern.search(t)]
