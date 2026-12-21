"""Autoactualización del agente de Windows: solo acepta código íntegro y válido."""

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "windows"))
import windows_agent as ag  # noqa: E402

OLD = 'VERSION = "1"\ndef main():\n    return 0\n'
NEW = 'VERSION = "2"\ndef main():\n    return 0\n'


def _resp(code, version="2", fingerprint=None):
    return {"version": version, "code": code, "sha256": fingerprint or hashlib.sha256(code.encode()).hexdigest()}


def _try_out(tmp_path, monkeypatch, resp, cfg=None):
    yo = tmp_path / "windows_agent.py"
    yo.write_text(OLD)
    monkeypatch.setattr(ag, "_request", lambda *a, **k: resp)
    return ag.update(cfg or {}, yo), yo


def test_updates_and_leaves_backup(tmp_path, monkeypatch):
    fact, yo = _try_out(tmp_path, monkeypatch, _resp(NEW))
    assert fact and yo.read_text() == NEW and yo.with_suffix(".bak").read_text() == OLD


def test_equal_does_nothing(tmp_path, monkeypatch):
    assert not _try_out(tmp_path, monkeypatch, _resp(OLD, "1"))[0]


def test_rejects_it_broken(tmp_path, monkeypatch):
    for resp in (_resp(NEW, fingerprint="0" * 64), _resp('VERSION = "2"\ndef main(:\n'),
                 _resp("print(1)\n", "2"), {"code": 5}):
        fact, yo = _try_out(tmp_path, monkeypatch, resp)
        assert not fact and yo.read_text() == OLD


def test_can_deactivate(tmp_path, monkeypatch):
    assert not _try_out(tmp_path, monkeypatch, _resp(NEW), {"AUTOACTUALIZAR": "0"})[0]
