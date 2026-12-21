"""El agente de Windows abre el panel con un ticket y no lo deja en el texto de vuelta."""

import windows_agent as aw


def test_open_workshop_carries_a_ticket_without_returning_it(monkeypatch):
    open_ones = []
    monkeypatch.setattr(aw, "_request", lambda cfg, path, body=None, wait=15: {"ticket": "a" * 32})
    monkeypatch.setattr(aw, "_open_app", lambda url, monitor: (open_ones.append(url) or True, f"Abierto: {url}"))
    ok, text = aw._open_web({"WHITE_URL": "http://192.168.1.10:8700"}, "open_workshop", "", False, {"view": "camera"})
    assert ok and open_ones == ["http://192.168.1.10:8700/?ticket=" + "a" * 32 + "#camera"]
    assert "ticket" not in text and "a" * 32 not in text


def test_without_ticket_opens_equal(monkeypatch):
    open_ones = []
    def fails(*a, **k):
        raise OSError("sin red")
    monkeypatch.setattr(aw, "_request", fails)
    monkeypatch.setattr(aw, "_open_app", lambda url, monitor: (open_ones.append(url) or True, "ok"))
    aw._open_web({"WHITE_URL": "http://192.168.1.10:8700"}, "open_workshop", "", False, {})
    assert open_ones == ["http://192.168.1.10:8700/#workshop"]


def test_mode_trial_does_not_ask_ticket(monkeypatch):
    monkeypatch.setattr(aw, "_request", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no debe pedirlo")))
    ok, text = aw._open_web({"WHITE_URL": "http://192.168.1.10:8700"}, "open_workshop", "", True, {})
    assert ok and text.startswith("Haría")
