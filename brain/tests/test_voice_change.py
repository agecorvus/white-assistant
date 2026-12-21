from types import SimpleNamespace

from white import undo
from white.tools import voice

from .conftest import do_config


def _ctx(tmp_path):
    return SimpleNamespace(cfg=do_config(tmp_path), who="panel")


def test_change_voice_and_undo(tmp_path):
    ctx = _ctx(tmp_path)
    r = voice.change_voice(ctx, {"voice": "Matilda"})
    assert r.ok
    f = tmp_path / "voice_eleven.txt"
    assert f.read_text().strip() == "XrExE9andKIg1WjnnlVkGX"
    undo.APPLY["voice_previous"](ctx, r.data["undo"]["data"])
    assert not f.exists()


def test_voice_unknown(tmp_path):
    r = voice.change_voice(_ctx(tmp_path), {"voice": "x; rm -rf"})
    assert not r.ok
