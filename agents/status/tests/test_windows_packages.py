"""Installing programs on the PC: allowlist, trial and odd names (winget is never run)."""

import windows_agent as ag

CFG = {"TASKS": "1", "ACTIONS": "install_package"}


def test_install_on_the_pc(monkeypatch):
    commands = []
    monkeypatch.setattr(ag, "_run", lambda command, wait=30: (commands.append(command), (True, "ok"))[1])
    assert not ag.do_task({"TASKS": "1"}, {"action": "install_package", "params": {"package": "vlc"}})[0]
    assert not ag.do_task(CFG, {"action": "install_package", "params": {"package": "--manifest x"}})[0]
    assert not commands
    ok, text = ag.do_task(CFG, {"action": "install_package", "params": {"package": "vlc"}, "trial": True})
    assert ok and "I would do" in text and commands[-1][:2] == ["winget", "show"]
    ag.do_task(CFG, {"action": "install_package", "params": {"package": "vlc"}})
    assert commands[-1][:3] == ["winget", "install", "vlc"]
