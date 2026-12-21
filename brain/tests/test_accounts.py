"""External accounts (point 12), no network."""

import json
from types import SimpleNamespace

from white import accounts as c
from white.tools import accounts as _tools  # noqa: F401  registers the tools
from white.tools.base import LOG

RSS = b"<rss><channel><item><title>One</title></item><item><title>Two</title></item></channel></rss>"


def fake(req, timeout=10):
    u = req.full_url
    if "messages?q" in u:
        return json.dumps({"messages": [{"id": "1"}]}).encode()
    if "/messages/1" in u:
        return json.dumps({"payload": {"headers": [{"name": "From", "value": "a@b"}, {"name": "Subject", "value": "Hello"}]}}).encode()
    if "events" in u:
        return json.dumps({"items": [{"summary": "Dentista", "start": {"dateTime": "2026-12-13T10:00"}}]}).encode()
    if u.endswith("rss"):
        return RSS
    raise OSError("down")


def ctx(env):
    return SimpleNamespace(env_accounts=env, open_accounts=fake)


def test_inventory_does_not_show_values():
    inv = c.inventory({"GOOGLE_ACCESS_TOKEN": "secret123"})
    assert inv[0]["configured"] and "secret123" not in json.dumps(inv)
    r = LOG["connected_accounts"].function(ctx({"GOOGLE_ACCESS_TOKEN": "secret123"}), {})
    assert "secret123" not in r.text


def test_without_credentials_says_what_missing():
    for n in ("read_mail", "read_calendar", "read_news"):
        r = LOG[n].function(ctx({}), {})
        assert not r.ok and r.data["missing"]


def test_mail_calendar_and_news():
    e = {"GOOGLE_ACCESS_TOKEN": "t", "RSS_FEEDS": "https://x/rss,https://down/y"}
    assert "Hello" in LOG["read_mail"].function(ctx(e), {}).text
    assert "Dentista" in LOG["read_calendar"].function(ctx(e), {}).text
    r = LOG["read_news"].function(ctx(e), {})
    assert "One" in r.text and len(r.data["news"]) == 2


def test_are_read_only():
    for n in ("connected_accounts", "read_mail", "read_calendar", "read_news"):
        assert not LOG[n].control and not LOG[n].confirm
