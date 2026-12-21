"""Watchdog tests (no network and no Docker: everything is faked)."""

from datetime import datetime, timedelta, timezone

import watchdog as v

NOW = datetime(2026, 12, 5, 20, 0, tzinfo=timezone(timedelta(hours=1)))


def cfg(restart=False):
    return {"services": {"brain": ("http://x/health", "white-brain"),
                          "query": ("http://y/health", "white-query")},
            "restart": restart, "failures_restart": 3, "max_restarts_hour": 2}


def health(down):
    return lambda url: (False, "ConnectionRefusedError") if any(c in url for c in down) else (True, "")


def test_everything_okay():
    e, lines = v.sweep(cfg(), {}, NOW, health([]), lambda c: "running")
    assert all(s["ok"] for s in e["services"].values()) and lines == []


def test_outage_and_recovery_are_noted():
    e, lines = v.sweep(cfg(), {}, NOW, health(["y/"]), lambda c: "running")
    assert not e["services"]["query"]["ok"] and "not responding" in lines[0]
    e2, lines2 = v.sweep(cfg(), e, NOW + timedelta(minutes=10), health([]), lambda c: "running")
    assert e2["outages"][0]["service"] == "query" and "responding again" in lines2[0]
    # An outage that continues is not noted again on every sweep.
    e3, l3 = v.sweep(cfg(), e, NOW + timedelta(minutes=5), health(["y/"]), lambda c: "running")
    assert l3 == [] and e3["services"]["query"]["failures"] == 2


def test_does_not_restart_if_not_allowed():
    restarted = []
    e = {}
    for i in range(5):
        e, _ = v.sweep(cfg(False), e, NOW + timedelta(minutes=5 * i), health(["x/"]), lambda c: "running",
                        lambda c: restarted.append(c) or (True, ""))
    assert restarted == []


def test_restarts_after_three_failures_with_a_cap():
    restarted = []
    e = {}
    for i in range(12):
        e, _ = v.sweep(cfg(True), e, NOW + timedelta(minutes=5 * i), health(["x/"]), lambda c: "running",
                        lambda c: restarted.append(c) or (True, ""))
    # 3rd, 6th... sweep; at most 2 per hour (12 sweeps = 55 min).
    assert restarted == ["white-brain", "white-brain"]


def test_does_not_start_what_was_stopped_by_hand():
    restarted = []
    e = {}
    for i in range(4):
        e, _ = v.sweep(cfg(True), e, NOW + timedelta(minutes=5 * i), health(["x/"]), lambda c: "exited",
                        lambda c: restarted.append(c) or (True, ""))
    assert restarted == [] and e["services"]["brain"]["error"]


def test_save_and_note(tmp_path):
    path = tmp_path / "watchdog.json"
    v.save_json(str(path), {"a": 1})
    assert path.read_text().strip().startswith("{")
    note = tmp_path / "Watchdog.md"
    v.note_vault(str(note), ["- line 1"])
    v.note_vault(str(note), ["- line 2"])
    text = note.read_text()
    assert text.startswith("# White's watchdog") and "line 1" in text and "line 2" in text
    v.note_vault(str(tmp_path / "no" / "exists.md"), ["x"])   # without the folder it does nothing


def test_read_config(tmp_path):
    f = tmp_path / "v.env"
    f.write_text("RESTART=yes\nSERVICES=brain|http://a/health|c1,voice|http://b/health\n")
    c = v.read_config(str(f))
    assert c["restart"] and c["services"] == {"brain": ("http://a/health", "c1"), "voice": ("http://b/health", "")}
