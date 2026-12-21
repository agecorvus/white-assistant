"""Tasks of the Windows agent (nothing is run)."""

import windows_agent


def test_windows_without_tasks_accepts_nothing():
    w = windows_agent
    assert w.permitted({}) == []
    assert w.do_task({}, {"action": "turn_off_machine"})[0] is False


def test_windows_terminal_only_with_permission():
    w = windows_agent
    assert "terminal" not in w.permitted({"TASKS": "1", "ACTIONS": "ping,terminal"})
    assert "terminal" in w.permitted({"TASKS": "1", "TERMINAL": "1"})


def test_windows_only_opens_listed_apps():
    w = windows_agent
    cfg = {"TASKS": "1", "ACTIONS": "open_app", "APPS": "notes=notepad.exe"}
    ok, txt = w.do_task(cfg, {"action": "open_app", "params": {"app": "cmd"}})
    assert not ok and "APPS" in txt
    assert w.do_task(cfg, {"action": "open_app", "params": {"app": "notes"}, "trial": True})[0]


def test_windows_power_in_trial_does_not_run():
    w = windows_agent
    cfg = {"TASKS": "1", "ACTIONS": "turn_off_machine"}
    ok, txt = w.do_task(cfg, {"action": "turn_off_machine", "trial": True})
    assert ok and "shutdown" in txt


def test_windows_change_system():
    w = windows_agent
    cfg = {"TASKS": "1", "ACTIONS": "change_system"}
    assert w.do_task(cfg, {"action": "change_system", "params": {"system": "windows"}})[0]
    ok, txt = w.do_task(cfg, {"action": "change_system", "params": {"system": "macos"}})
    assert not ok and "Invalid" in txt


def test_windows_open_url_only_http_and_domains_allowed():
    w = windows_agent
    cfg = {"TASKS": "1", "ACTIONS": "open_url,open_chrome,open_workshop", "DOMAINS": "example.com",
           "WHITE_URL": "http://192.168.1.10:8700"}
    ok, txt = w.do_task(cfg, {"action": "open_url", "params": {"url": "https://www.example.com/x"}, "trial": True})
    assert ok and txt.startswith("I would do")
    for wrong in ("file:///etc/passwd", "javascript:alert(1)", "https://other.org/", "https://a@example.com/",
                 "https://example.com/\nx", "https://example.com/ x", "https://evil-example.com/"):
        ok, txt = w.do_task(cfg, {"action": "open_url", "params": {"url": wrong}, "trial": True})
        assert not ok, wrong
    ok, txt = w.do_task(cfg, {"action": "open_chrome", "params": {"url": "https://example.com"}, "trial": True})
    assert ok and "Chrome" in txt
    ok, txt = w.do_task(cfg, {"action": "open_workshop", "params": {}, "trial": True})
    assert ok and "192.168.1.10:8700" in txt
    assert txt.endswith("/#workshop"), txt
    ok, txt = w.do_task(cfg, {"action": "open_workshop", "params": {"view": "camera"}, "trial": True})
    assert ok and txt.endswith("/#camera"), txt
    ok, _ = w.do_task({**cfg, "DOMAINS": ""}, {"action": "open_url", "params": {"url": "https://example.com"}, "trial": True})
    assert not ok  # without DOMAINS nothing is opened
