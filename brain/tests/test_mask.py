"""Masking of secrets by value and by shape."""

import logging

from white import mask as m


def setup_function(_):
    m.forget_everything()


def test_registered_value_is_hidden_and_short_one_is_not():
    m.record("long-secret-123")
    m.record("abc")  # too short: ignored
    assert m.mask("x long-secret-123 and abc") == "x *** and abc"


def test_shapes_typical():
    assert "sk-" not in m.mask("key sk-abcdefghijklmnopqrstuvwxyz")
    assert "tok123456789" not in m.mask("Authorization: Bearer tok123456789abc")
    assert "hunter22" not in m.mask("password=hunter22")
    assert "pass99" not in m.mask("http://user:pass99@host/x")
    assert m.mask("http://user:pass99@host/x").endswith("@host/x")


def test_normal_text_is_unchanged_and_non_text_passes():
    assert m.mask("hello world") == "hello world"
    assert m.mask(None) is None
    assert m.mask(5) == 5


def test_environment(monkeypatch):
    monkeypatch.setenv("MI_TOKEN_X", "value-from-environment")
    assert "value-from-environment" not in m.mask("goes value-from-environment ok")


def test_data_nested():
    m.record("long-secret-123")
    r = m.mask_data({"a": ["long-secret-123", 1], "b": {"c": "long-secret-123"}})
    assert r == {"a": ["***", 1], "b": {"c": "***"}}


def test_filter_of_logs():
    m.record("long-secret-123")
    rec = logging.LogRecord("x", logging.INFO, "f", 1, "data %s", ("long-secret-123",), None)
    assert m.FilterSecrets().filter(rec)
    assert "secret" not in rec.msg
