"""TrueNAS apps: checking, updating and installing them (midclt is faked)."""

import json

from white_agent import shell, truenas
from white_agent.tasks import do_task


def _fake_midclt(monkeypatch, apps, cpu="0.50%"):
    """Fakes midclt and docker stats; notes down what is run."""
    completed = []

    def output(command, wait=30):
        completed.append(command)
        if command[:3] == ["midclt", "call", "app.query"]:
            return True, json.dumps(apps)
        if command[:3] == ["midclt", "call", "app.upgrade_summary"]:
            return True, json.dumps({"upgrade_human_version": "2026.12.0_2.0.44", "changelog": "Several fixes"})
        if command[:2] == ["docker", "stats"]:
            return True, f"ix-{apps[0]['name']}-{apps[0]['name']}-1\t{cpu}\nix-other-1\t90%"
        if command[:4] == ["midclt", "call", "-j", "app.upgrade"]:
            apps[0].update(upgrade_available=False, human_version="2026.12.0_2.0.44")
            return True, "null"
        return False, "unexpected command"
    monkeypatch.setattr(shell, "output", output)
    return completed


def _app():
    return [{"name": "cloudflared", "state": "RUNNING", "upgrade_available": True,
             "version": "2.0.43", "human_version": "2026.11.2_2.0.43"}]


def test_check_updates(monkeypatch):
    _fake_midclt(monkeypatch, _app())
    ok, text = do_task({}, {"action": "check_updates"})
    assert ok and "cloudflared" in text and "2026.12.0_2.0.44" in text and "Several fixes" in text


def test_update_app_trial_changes_nothing(monkeypatch):
    completed = _fake_midclt(monkeypatch, _app())
    cfg = {"ACTIONS": "update_app"}
    ok, text = do_task(cfg, {"action": "update_app", "params": {"app": "cloudflared"}, "trial": True})
    assert ok and "I would do" in text and "not in use" in text and "2.0.43" in text
    assert not any("app.upgrade" in o for o in completed)


def test_update_app_for_real_but_not_while_in_use(monkeypatch):
    cfg = {"ACTIONS": "update_app"}
    task = {"action": "update_app", "params": {"app": "cloudflared"}}
    _fake_midclt(monkeypatch, _app(), cpu="35%")
    ok, text = do_task(cfg, task)
    assert not ok and "in use" in text
    completed = _fake_midclt(monkeypatch, _app())
    ok, text = do_task(cfg, task)
    assert ok and "from 2026.11.2_2.0.43 to 2026.12.0_2.0.44" in text and "rollback" in text
    assert ["midclt", "call", "-j", "app.upgrade", "cloudflared",
            '{"app_version": "latest", "snapshot_hostpaths": true}'] in completed
    # Without permission in ACTIONS, nothing.
    assert not do_task({}, task)[0]


def test_install_app_takes_a_snapshot_first(monkeypatch):
    calls = []

    def midclt(*args, wait=60):
        calls.append(args[0])
        if args[0] == "app.available":
            return [{"name": "jellyfin", "train": "community", "latest_app_version": "10.10"}], ""
        if args[0] == "app.query":
            return [{"name": "immich"}], ""
        if args[0] == "docker.config":
            return {"pool": "jellyfin"}, ""
        if args[0] == "zfs.snapshot.create":
            return {"name": "x"}, ""
        return None, "?"
    monkeypatch.setattr(truenas, "_midclt", midclt)
    monkeypatch.setattr(shell, "output", lambda command, wait=30: (True, "{}"))
    cfg = {"ACTIONS": "install_app"}
    ok, text = do_task(cfg, {"action": "install_app", "params": {"app": "jellyfin"}, "trial": True})
    assert ok and "snapshot jellyfin/ix-apps@white-before-install-jellyfin" in text
    assert "zfs.snapshot.create" not in calls
    ok, text = do_task(cfg, {"action": "install_app", "params": {"app": "jellyfin"}})
    assert ok and "Snapshot taken first" in text and "zfs.snapshot.create" in calls
    ok, text = do_task(cfg, {"action": "install_app", "params": {"app": "immich"}})
    assert not ok and "already installed" in text
