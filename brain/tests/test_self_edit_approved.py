"""Self-editing with approval (point 11)."""

from white.tools import self_edit as ae
from white.tools import approved_self_edit as aa

from .test_self_edit import environment  # noqa: F401


def _prop(ctx, path="brain/a.py"):
    r = aa.propose_change(ctx, {"path": path, "former": "x = 1", "new": "x = 5", "reason": "t"})
    return r


def test_propose_changes_nothing(environment):
    root, ctx = environment
    r = _prop(ctx)
    assert r.ok and "approved" in r.text
    assert "x = 1" in (root / "brain" / "a.py").read_text()


def test_only_since_panel(environment):
    _, ctx = environment
    ctx.who = "voice"
    assert not _prop(ctx).ok


def test_bad_syntax_is_not_proposed(environment):
    _, ctx = environment
    r = aa.propose_change(ctx, {"path": "brain/a.py", "former": "x = 1", "new": "x = (", "reason": "t"})
    assert not r.ok


def test_approve_and_undo(environment):
    root, ctx = environment
    pid = _prop(ctx).data["id"]
    assert not aa.approve_change(ctx, {"id": pid, "word": "vale"}).ok
    assert aa.approve_change(ctx, {"id": pid, "word": "Approved"}).ok
    assert "x = 5" in (root / "brain" / "a.py").read_text()
    assert not aa.approve_change(ctx, {"id": pid, "word": "approved"}).ok  # already resolved
    assert aa.undo_last_change(ctx, {}).ok
    assert "x = 1" in (root / "brain" / "a.py").read_text()
    assert not aa.undo_last_change(ctx, {}).ok


def test_protected_asks_double_confirmation(environment):
    root, ctx = environment
    (root / "brain" / "spending.py").write_text("x = 1\n", encoding="utf-8")
    r = _prop(ctx, "brain/spending.py")
    assert r.data["protected"]
    pid = r.data["id"]
    assert not aa.approve_change(ctx, {"id": pid, "word": "approved"}).ok
    assert aa.approve_change(ctx, {"id": pid, "word": "approved", "confirm_protection": True}).ok
