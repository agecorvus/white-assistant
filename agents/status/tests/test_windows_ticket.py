"""The Windows agent opens the panel with a ticket and does not leave it in the text it returns."""

import windows_agent as aw


def test_open_workshop_carries_a_ticket_without_returning_it(monkeypatch):
    opened = []
    monkeypatch.setattr(aw, "_request", lambda cfg, path, body=None, wait=15: {"ticket": "a" * 32})
    monkeypatch.setattr(aw, "_open_app", lambda url, monitor: (opened.append(url) or True, f"Opened: {url}"))
    ok, text = aw._open_web({"WHITE_URL": "http://192.168.1.10:8700"}, "open_workshop", "", False, {"view": "camera"})
    assert ok and opened == ["http://192.168.1.10:8700/?ticket=" + "a" * 32 + "#camera"]
    assert "ticket" not in text and "a" * 32 not in text


def test_it_opens_without_a_ticket_too(monkeypatch):
    opened = []
    def fails(*a, **k):
        raise OSError("no network")
    monkeypatch.setattr(aw, "_request", fails)
    monkeypatch.setattr(aw, "_open_app", lambda url, monitor: (opened.append(url) or True, "ok"))
    aw._open_web({"WHITE_URL": "http://192.168.1.10:8700"}, "open_workshop", "", False, {})
    assert opened == ["http://192.168.1.10:8700/#workshop"]


def test_a_trial_does_not_ask_for_a_ticket(monkeypatch):
    monkeypatch.setattr(aw, "_request", lambda *a, **k: (_ for _ in ()).throw(AssertionError("it must not ask for one")))
    ok, text = aw._open_web({"WHITE_URL": "http://192.168.1.10:8700"}, "open_workshop", "", True, {})
    assert ok and text.startswith("I would do")
