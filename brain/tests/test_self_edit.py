"""Self-editing: White reads and changes its code with the handbrake on."""

from types import SimpleNamespace

import pytest

from white import undo
from white.tools import self_edit as ae

from .conftest import do_config


@pytest.fixture
def environment(tmp_path, monkeypatch):
    root = tmp_path / "source"
    (root / "brain").mkdir(parents=True)
    (root / "brain" / "a.py").write_text("x = 1\ny = 2\n", encoding="utf-8")
    (root / "brain" / "dup.py").write_text("z = 1\nz = 1\n", encoding="utf-8")
    (root / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (root / "strongbox.py").write_text("c = 1\n", encoding="utf-8")
    monkeypatch.setattr(ae, "ROOT", root)
    data = tmp_path / "data"
    data.mkdir()
    ctx = SimpleNamespace(cfg=do_config(data), who="panel")
    return root, ctx


def test_path_outside_and_forbidden(environment):
    _, ctx = environment
    for path in ("../x.py", ".env", "strongbox.py"):
        r = ae.read_source(ctx, {"path": path})
        assert not r.ok


def test_read_source(environment):
    _, ctx = environment
    r = ae.read_source(ctx, {"path": "brain/a.py"})
    assert r.ok and "1: x = 1" in r.text


def test_fragment_not_unique(environment):
    _, ctx = environment
    r = ae.edit_source(ctx, {"path": "brain/dup.py", "former": "z = 1", "new": "z = 2", "reason": "t"})
    assert not r.ok


def test_syntax_error_changes_nothing(environment):
    root, ctx = environment
    r = ae.edit_source(ctx, {"path": "brain/a.py", "former": "x = 1", "new": "x = (", "reason": "t"})
    assert not r.ok
    assert (root / "brain" / "a.py").read_text(encoding="utf-8") == "x = 1\ny = 2\n"


def test_edit_and_undo(environment):
    root, ctx = environment
    r = ae.edit_source(ctx, {"path": "brain/a.py", "former": "x = 1", "new": "x = 5", "reason": "t"})
    assert r.ok
    assert "x = 5" in (root / "brain" / "a.py").read_text(encoding="utf-8")
    rec = r.data["undo"]
    assert rec["kind"] == "restore_source"
    undo.APPLY["restore_source"](ctx, rec["data"])
    assert (root / "brain" / "a.py").read_text(encoding="utf-8") == "x = 1\ny = 2\n"


def test_edits_and_restores_without_able_copy_permissions(environment, monkeypatch):
    root, ctx = environment

    def without_permission(*a, **k):   # like the NAS ACL
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(ae.shutil, "copystat", without_permission)
    r = ae.edit_source(ctx, {"path": "brain/a.py", "former": "x = 1", "new": "x = 5", "reason": "t"})
    assert r.ok
    assert ae.restore_source(ctx, r.data["undo"]["data"]).ok
    assert (root / "brain" / "a.py").read_text(encoding="utf-8") == "x = 1\ny = 2\n"


def test_backup_foreign_rejected(environment, tmp_path):
    _, ctx = environment
    foreign = tmp_path / "other.py"
    foreign.write_text("evil\n", encoding="utf-8")
    r = ae.restore_source(ctx, {"path": "brain/a.py", "backup": str(foreign)})
    assert not r.ok


def test_failures(environment):
    _, ctx = environment
    assert "no open faults" in ae.list_failures(ctx, {}).text
    r = ae.note_failure(ctx, {"description": "no hablas"})
    assert r.data["id"] == 1
    assert "no hablas" in ae.list_failures(ctx, {}).text
    assert ae.close_failure(ctx, {"id": 1}).ok
    assert "no open faults" in ae.list_failures(ctx, {}).text
    assert not ae.close_failure(ctx, {"id": 9}).ok
