"""Instalar programas en el PC: lista blanca, simulación y nombres raros (sin ejecutar winget)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "windows"))
import windows_agent as ag  # noqa: E402

CFG = {"TASKS": "1", "ACTIONS": "install_package"}


def test_install_in_the_pc(monkeypatch):
    commands = []
    monkeypatch.setattr(ag, "_run", lambda command, wait=30: (commands.append(command), (True, "ok"))[1])
    assert not ag.do_task({"TASKS": "1"}, {"action": "install_package", "params": {"package": "vlc"}})[0]
    assert not ag.do_task(CFG, {"action": "install_package", "params": {"package": "--manifest x"}})[0]
    assert not commands
    ok, text = ag.do_task(CFG, {"action": "install_package", "params": {"package": "vlc"}, "trial": True})
    assert ok and "Haría" in text and commands[-1][:2] == ["winget", "show"]
    ag.do_task(CFG, {"action": "install_package", "params": {"package": "vlc"}})
    assert commands[-1][:3] == ["winget", "install", "vlc"]
