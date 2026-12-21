"""Offline encyclopedia: the tool and its rule (no AI)."""

from white.tools import encyclopedia as enc
from white.tools.base import LOG


class _Ctx:
    pass


def test_without_file_it_says_so_and_does_not_crash(monkeypatch, tmp_path):
    monkeypatch.setenv("WHITE_ENCYCLOPEDIA", str(tmp_path))
    r = LOG["encyclopedia"].function(_Ctx(), {"query": "Jupiter"})
    assert not r.ok and "encyclopedia" in r.text


def test_with_file_returns_title_and_summary(monkeypatch, tmp_path):
    (tmp_path / "w.zim").write_bytes(b"x")
    monkeypatch.setenv("WHITE_ENCYCLOPEDIA", str(tmp_path))
    monkeypatch.setattr(enc, "search", lambda q, forum=None: ("Jupiter", "It is the largest planet in the solar system."))
    r = LOG["encyclopedia"].function(_Ctx(), {"query": "Jupiter"})
    assert r.ok and r.text.startswith("Jupiter:")


def test_query_empty_question():
    assert not LOG["encyclopedia"].function(_Ctx(), {"query": " "}).ok


def test_text_flat_removes_labels_and_tables():
    t = enc._text_flat(b"<p>Hello <b>Sam</b></p><table><tr><td>x</td></tr></table><script>y</script>")
    assert t == "Hello Sam"


def test_forum_without_file_it_says(monkeypatch, tmp_path):
    monkeypatch.setenv("WHITE_ENCYCLOPEDIA", str(tmp_path))
    r = LOG["encyclopedia"].function(_Ctx(), {"query": "pull-up resistor", "forum": "electronics"})
    assert not r.ok


def test_forum_with_file_passes_the_forum(monkeypatch, tmp_path):
    (tmp_path / "technical").mkdir()
    (tmp_path / "technical" / "electronics.zim").write_bytes(b"x")
    monkeypatch.setenv("WHITE_ENCYCLOPEDIA", str(tmp_path))
    seen = {}
    monkeypatch.setattr(enc, "search", lambda q, forum=None: seen.update(forum=forum) or ("Q", "A"))
    r = LOG["encyclopedia"].function(_Ctx(), {"query": "pull-up", "forum": "electronics"})
    assert r.ok and seen["forum"] == "electronics"


def test_clean_forum_removes_menus_and_dates():
    t = ("Pull-up? - Electrical Engineering Stack Exchange Questions Tags Users About Home Questions Tags Users About "
         "Pull-up? Asked May 10 '19 at 20:36 Active May 17 '19 at 01:50 Viewed 3,200 times 19 On many of my designs there are ICs")
    assert enc.clean_forum(t).startswith("On many of my designs")
