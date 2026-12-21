"""The update notice after approving a change."""

from white.tools import approved_self_edit as aa
from white.tools.base import Result


def test_approve_leaves_requested_the_upgrade(tmp_path, monkeypatch):
    (tmp_path / "proposals").mkdir()
    (tmp_path / "proposals" / "1.json").write_text(
        '{"id": "1", "path": "panel/x.js", "former": "a", "new": "b", "reason": "m", '
        '"protected": false, "status": "pending"}', encoding="utf-8")
    monkeypatch.setattr(aa.ae, "_data", lambda ctx: tmp_path)
    monkeypatch.setattr(aa.ae, "edit_source", lambda ctx, p: Result("Done."))
    r = aa.approve_change(type("C", (), {"who": "panel"})(), {"id": "1", "word": "approved"})
    assert r.ok and (tmp_path / "update.requested").read_text(encoding="utf-8") == "1\n"
