"""ElevenLabs in voice_server: uses the API if there is a key, and if it fails falls back to Piper."""

import io
import wave

import pytest

from white import server_voice as vs


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    monkeypatch.setenv("WHITE_DATA", str(tmp_path))
    vs._cache.clear()
    monkeypatch.setattr(vs, "_eleven_down_until", 0.0)
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)


def test_without_key_does_not_use_elevenlabs():
    assert not vs.uses_elevenlabs()


def test_with_key_returns_wav_and_sends_the_key_in_the_header(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "key-de-trial")
    seen = {}

    def fake(req, timeout=0):
        seen["url"], seen["cab"] = req.full_url, dict(req.header_items())
        return _Resp(b"\x01\x02" * 4000)

    monkeypatch.setattr(vs.urllib.request, "urlopen", fake)
    wav = vs.synthesize("Hello, Sam")
    with wave.open(io.BytesIO(wav)) as w:
        assert w.getframerate() == 22050 and w.getsampwidth() == 2
    assert "pcm_22050" in seen["url"] and "key-de-trial" not in seen["url"]
    assert seen["cab"]["Xi-api-key"] == "key-de-trial"


def test_falls_back_to_piper_if_elevenlabs_fails(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "x")

    def broken(req, timeout=0):
        raise OSError("no network")

    monkeypatch.setattr(vs.urllib.request, "urlopen", broken)
    monkeypatch.setattr(vs, "model", lambda: None)
    with pytest.raises(vs.WithoutVoice):   # no Piper in the test: what counts is that it does not break with something else
        vs.synthesize("Hello")
    assert vs._eleven_down_until > 0


def test_repeated_phrase_comes_from_disk_without_paying_again(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "x")
    calls = []

    def fake(req, timeout=0):
        calls.append(1)
        return _Resp(b"\x01\x02" * 4000)

    monkeypatch.setattr(vs.urllib.request, "urlopen", fake)
    a = vs.synthesize("One moment, Sam.")
    vs._cache.clear()   # as after restarting the brain
    b = vs.synthesize("One moment, Sam.")
    assert a == b and len(calls) == 1
