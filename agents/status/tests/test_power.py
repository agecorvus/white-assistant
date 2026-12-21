"""Turning machines off, choosing the next boot and waking others up."""

from white_agent import power, shell
from white_agent.tasks import do_task


def _pc(monkeypatch):
    """Fakes the PC: records the commands instead of running them."""
    completed = {"output": [], "deferred": []}
    monkeypatch.setattr(shell, "output", lambda command, *a, **k: (completed["output"].append(command), (True, ""))[1])
    monkeypatch.setattr(power, "_deferred", lambda command, wait: completed["deferred"].append((command, wait)))
    cfg = {"ACTIONS": "turn_off_machine,restart_machine,suspend_machine,change_system", "WAIT_POWER": "3"}
    return cfg, completed


def test_power_trial_does_nothing(monkeypatch):
    cfg, completed = _pc(monkeypatch)
    ok, text = do_task(cfg, {"action": "turn_off_machine", "params": {}, "trial": True})
    assert ok and "turn off" in text and "3 s" in text
    assert completed["deferred"] == []
    assert all(o[0] == "loginctl" for o in completed["output"])


def test_real_power_action_is_postponed(monkeypatch):
    cfg, completed = _pc(monkeypatch)
    ok, text = do_task(cfg, {"action": "restart_machine", "params": {}, "trial": False})
    assert ok and "restart" in text
    assert completed["deferred"] == [(["systemctl", "reboot"], 3.0)]


def test_change_system_chooses_boot_and_restarts(monkeypatch):
    cfg, completed = _pc(monkeypatch)
    ok, text = do_task(cfg, {"action": "change_system", "params": {"system": "windows"}, "trial": False})
    assert ok and "windows" in text
    assert ["systemctl", "start", "white-choose-boot@windows.service"] in completed["output"]
    assert completed["deferred"] == [(["systemctl", "reboot"], 3.0)]


def test_change_system_rejects_other(monkeypatch):
    cfg, completed = _pc(monkeypatch)
    for wrong in ("macos", "windows; rm -rf /", ""):
        ok, text = do_task(cfg, {"action": "change_system", "params": {"system": wrong}, "trial": False})
        assert not ok and "Invalid" in text
    assert completed == {"output": [], "deferred": []}


def test_change_system_does_not_restart_on_failure(monkeypatch):
    cfg, completed = _pc(monkeypatch)
    monkeypatch.setattr(shell, "output", lambda command, *a, **k: (False, "Access denied"))
    ok, text = do_task(cfg, {"action": "change_system", "params": {"system": "fedora"}, "trial": False})
    assert not ok and "Access denied" in text
    assert completed["deferred"] == []


def test_power_outside_the_allowlist(monkeypatch):
    _, completed = _pc(monkeypatch)
    ok, text = do_task({"ACTIONS": "ping"}, {"action": "turn_off_machine", "params": {}, "trial": False})
    assert not ok and "does not allow" in text
    assert completed["deferred"] == []


def test_wol_trial_sends_nothing(monkeypatch):
    def no_socket(*a, **k):
        raise AssertionError("a trial must not open any socket")
    monkeypatch.setattr(power.socket, "socket", no_socket)
    cfg = {"ACTIONS": "turn_on_machine"}
    ok, text = do_task(cfg, {"action": "turn_on_machine", "params": {"mac": "aa:bb:cc:dd:ee:ff"}, "trial": True})
    assert ok and "I would do" in text


def test_wol_sends_the_magic_packet(monkeypatch):
    sent = []

    class SocketFake:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def setsockopt(self, *a): pass
        def sendto(self, data, target): sent.append((data, target))

    monkeypatch.setattr(power.socket, "socket", SocketFake)
    cfg = {"ACTIONS": "turn_on_machine"}
    ok, _ = do_task(cfg, {"action": "turn_on_machine", "params": {"mac": "aa:bb:cc:dd:ee:ff"}, "trial": False})
    assert ok and len(sent) == 1
    data, target = sent[0]
    assert target == ("255.255.255.255", 9)
    assert len(data) == 102
    assert data[:6] == b"\xff" * 6
    assert data[6:] == bytes.fromhex("aabbccddeeff") * 16


def test_wol_rejects_an_invalid_mac():
    cfg = {"ACTIONS": "turn_on_machine"}
    ok, _ = do_task(cfg, {"action": "turn_on_machine", "params": {"mac": "not-a-mac"}, "trial": True})
    assert not ok
