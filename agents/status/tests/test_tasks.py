"""The allowlist of actions, trials and the way results go back to the brain."""

from white_agent import VERSION, actions, link
from white_agent.tasks import do_task


def test_read_only_by_default():
    assert actions.permitted({}) == list(actions.READING)
    assert "terminal" not in actions.permitted({"ACTIONS": "terminal,restart_service"})
    assert actions.permitted({"ACTIONS": "disk_space,delete", "TERMINAL": "1"}) == ["disk_space", "terminal"]


def test_rejects_what_is_not_in_the_list():
    ok, output = do_task({}, {"action": "restart_service", "params": {"service": "ssh"}})
    assert not ok and "does not allow" in output
    ok, output = do_task({}, {"action": "terminal", "params": {"command": "id"}})
    assert not ok
    ok, _ = do_task({}, {"action": "service_status", "params": {"service": "x; reboot"}})
    assert not ok
    ok, _ = do_task({}, {"action": "ping", "params": {"host": "1.1.1.1 && reboot"}})
    assert not ok


def test_disk_space():
    ok, output = do_task({"DISKS": "/"}, {"action": "disk_space", "params": {}})
    assert ok and "GB free" in output


def test_terminal_trial_does_not_run(tmp_path):
    stamp = tmp_path / "stamp"
    cfg = {"TERMINAL": "1"}
    ok, output = do_task(cfg, {"action": "terminal", "params": {"command": f"touch {stamp}"}, "trial": True})
    assert ok and "I would do" in output and not stamp.exists()
    ok, output = do_task(cfg, {"action": "terminal", "params": {"command": f"touch {stamp} && echo done"}})
    assert ok and output == "done" and stamp.exists()


def test_log():
    r = actions.data_log({"ACTIONS": "disk_space"})
    assert r["capacities"] == ["disk_space"] and r["version"] == VERSION and r["system"]


def test_attend_returns_results(monkeypatch):
    sent = []
    monkeypatch.setattr(link, "_request", lambda cfg, path, body=None: sent.append((path, body)) or {})
    link.attend({}, [{"id": 7, "action": "disk_space", "params": {}}, "junk", {"without": "id"}])
    assert len(sent) == 1 and sent[0][0] == "/api/agents/tasks/7/result"
    assert sent[0][1]["ok"] is True
