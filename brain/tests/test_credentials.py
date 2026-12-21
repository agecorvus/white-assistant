"""use_credential and the secret mask (point 1)."""

import logging
from types import SimpleNamespace

import pytest

from white import mask
from white.strongbox import StrongboxStrong, generate_key
from white.tools import credentials
from white.tools.credentials import use_credential

SECRET = "xi-SuperSecret123456"


@pytest.fixture(autouse=True)
def clean():
    mask.forget_everything()
    yield
    mask.forget_everything()


def _ctx(tmp_path, save=True):
    strongbox = StrongboxStrong(tmp_path, generate_key())
    if save:
        strongbox.save("elevenlabs", SECRET, "", "voice")
    return SimpleNamespace(strongbox=strongbox, who="age", channel="test")


def _call(ctx, service="elevenlabs"):
    return use_credential.__wrapped__(ctx, {"service": service}) if hasattr(use_credential, "__wrapped__") \
        else use_credential(ctx, {"service": service})


def test_ok_without_filter_the_secret(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setitem(credentials.CHECKS, "elevenlabs", lambda s: seen.append(s) or True)
    r = _call(_ctx(tmp_path))
    assert r.text == "ok" and r.ok and seen == [SECRET]
    assert SECRET not in repr(r)


def test_failure_and_service_unknown(tmp_path, monkeypatch):
    monkeypatch.setitem(credentials.CHECKS, "elevenlabs", lambda s: False)
    (tmp_path / "a").mkdir(); (tmp_path / "b").mkdir(); (tmp_path / "c").mkdir()
    r = _call(_ctx(tmp_path / "a"))
    assert r.text == "failure" and not r.ok
    assert not _call(_ctx(tmp_path / "b"), "nobody").ok
    assert not _call(_ctx(tmp_path / "c", save=False)).ok


def test_masker_values_and_patterns():
    mask.record("value-registered-1")
    assert "value-registered-1" not in mask.mask("key registered-value-1 end")
    assert "sk-abcdefghijklmnop1234" not in mask.mask("use sk-abcdefghijklmnop1234 now")
    d = mask.mask_data({"a": ["value-registered-1"], "n": 3})
    assert d == {"a": ["***"], "n": 3}


def test_no_secret_in_the_logs(tmp_path, caplog, monkeypatch):
    mask.install_in_logs()
    monkeypatch.setitem(credentials.CHECKS, "elevenlabs", lambda s: True)
    _call(_ctx(tmp_path))  # the strongbox registers the secret in the mask
    with caplog.at_level(logging.INFO):
        logging.getLogger("white.trial").info("call with %s", SECRET)
        logging.getLogger("white.trial").warning("header xi-api-key: %s", SECRET)
    assert SECRET not in caplog.text and SECRET not in "".join(r.getMessage() for r in caplog.records)
