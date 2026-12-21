"""Pruebas del programa mínimo de encendido (sin micrófono ni cerebro)."""

import wake_listener as e


def test_only_the_phrase_exact():
    assert e.is_wake_phrase("White, enciéndete") and e.is_wake_phrase("ENCIÉNDETE!")
    assert not e.is_wake_phrase("enciende la luz")
    assert not e.is_wake_phrase("apágate")
    assert not e.is_wake_phrase("he dicho enciéndete ayer")


def test_white_is_the_wake_word():
    assert e.is_wake_phrase("White") and e.is_wake_phrase("Oye, White!")
    assert not e.is_wake_phrase("white noise") and not e.is_wake_phrase("el white es bonito")
    assert set(e.WORD) <= set(e.PHRASES) and set(e.FALLBACK) <= set(e.PHRASES)


def test_text_turns_on_only_with_the_phrase(capsys):
    times = e.listen_to_text(["hello", "enciende el pc", "White, enciéndete", "apágate"], e.read_config(None))
    assert times == 1


def test_config_and_simulation_do_not_use_the_network(tmp_path, monkeypatch):
    f = tmp_path / "c.env"
    f.write_text("ESCUCHA_URL=http://x:1\nESCUCHA_TOKEN=abc\n")
    cfg = e.read_config(str(f))
    assert cfg["URL"] == "http://x:1" and cfg["TOKEN"] == "abc"
    monkeypatch.setattr(e.urllib.request, "urlopen", lambda *a, **k: 1 / 0)
    assert e.turn_on(cfg, simulation=True)


def test_real_sends_post_with_token(monkeypatch):
    seen = []

    class R:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): pass

    monkeypatch.setattr(e.urllib.request, "urlopen", lambda req, timeout: seen.append(req) or R())
    assert e.turn_on({"URL": "http://x:1/", "TOKEN": "t"}, simulation=False)
    r = seen[0]
    assert r.full_url == "http://x:1/api/white/status" and r.get_header("Authorization") == "Bearer t"
