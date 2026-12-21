"""Moving files by voice: only inside <data>/files, never overwriting."""

from types import SimpleNamespace

import pytest

from white import undo
from white.tools import files as ar

from .conftest import do_config


@pytest.fixture
def ctx(tmp_path):
    c = SimpleNamespace(cfg=do_config(tmp_path), who="panel")
    root = tmp_path / "files"
    root.mkdir()
    (root / "report.txt").write_text("hello", encoding="utf-8")
    return c, root


def test_moves_to_a_new_folder_and_undoes(ctx):
    c, root = ctx
    r = ar.move_file(c, {"origin": "report.txt", "target": "documents"})
    assert r.ok and (root / "documents" / "report.txt").exists()
    assert not (root / "report.txt").exists()
    d = r.data["undo"]
    assert d
    ar.give_back(c, r.data["origin"], r.data["target"])
    assert (root / "report.txt").exists()


def test_does_not_overwrite(ctx):
    c, root = ctx
    (root / "documents").mkdir()
    (root / "documents" / "report.txt").write_text("other", encoding="utf-8")
    r = ar.move_file(c, {"origin": "report.txt", "target": "documents"})
    assert not r.ok and (root / "report.txt").read_text(encoding="utf-8") == "hello"


def test_rejects_outputs_and_hidden(ctx):
    c, root = ctx
    assert not ar.move_file(c, {"origin": "report.txt", "target": "../outside"}).ok
    assert not ar.move_file(c, {"origin": "../x", "target": "a"}).ok
    assert not ar.move_file(c, {"origin": "report.txt", "target": ".hides"}).ok


def test_list_all(ctx):
    c, _ = ctx
    assert "report.txt" in ar.list_files(c, {}).text


def test_registered_in_undo():
    assert "move_file_previous" in undo.APPLY


def test_rule_moves_with_extension():
    """"report.txt" arrives normalised as "report txt": the rule joins it again."""
    from white import rules
    r = next(x for x in rules.RULES if x.name == "move_file")
    m = r.pattern.match(rules.normalize("move the file report.txt to the folder documents"))
    assert m and m["o"] == "report" and m["e"] == "txt" and m["d"] == "documents"
    assert not r.pattern.match(rules.normalize("set the volume to 50"))
