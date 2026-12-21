"""Self-update of the Windows agent: it only accepts complete, valid code."""

import hashlib

import windows_agent as ag

OLD = 'VERSION = "1"\ndef main():\n    return 0\n'
NEW = 'VERSION = "2"\ndef main():\n    return 0\n'


def _resp(code, version="2", fingerprint=None):
    return {"version": version, "code": code, "sha256": fingerprint or hashlib.sha256(code.encode()).hexdigest()}


def _try_out(tmp_path, monkeypatch, resp, cfg=None):
    me = tmp_path / "windows_agent.py"
    me.write_text(OLD)
    monkeypatch.setattr(ag, "_request", lambda *a, **k: resp)
    return ag.update(cfg or {}, me), me


def test_updates_and_leaves_backup(tmp_path, monkeypatch):
    changed, me = _try_out(tmp_path, monkeypatch, _resp(NEW))
    assert changed and me.read_text() == NEW and me.with_suffix(".bak").read_text() == OLD


def test_same_version_does_nothing(tmp_path, monkeypatch):
    assert not _try_out(tmp_path, monkeypatch, _resp(OLD, "1"))[0]


def test_rejects_broken_code(tmp_path, monkeypatch):
    for resp in (_resp(NEW, fingerprint="0" * 64), _resp('VERSION = "2"\ndef main(:\n'),
                 _resp("print(1)\n", "2"), {"code": 5}):
        changed, me = _try_out(tmp_path, monkeypatch, resp)
        assert not changed and me.read_text() == OLD


def test_can_be_turned_off(tmp_path, monkeypatch):
    assert not _try_out(tmp_path, monkeypatch, _resp(NEW), {"SELF_UPDATE": "0"})[0]
