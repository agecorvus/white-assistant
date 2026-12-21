"""Server ear (without loading Whisper)."""

import pytest

from white import ear


def test_empty_audio_is_rejected():
    with pytest.raises(ear.WithoutEar):
        ear.transcribe(b"")


def test_huge_audio_is_rejected():
    with pytest.raises(ear.WithoutEar):
        ear.transcribe(b"x" * (ear.MAX_BYTES + 1))


def test_no_ear_without_model(tmp_path, monkeypatch):
    monkeypatch.setenv("WHITE_WHISPER", str(tmp_path))
    assert ear.available() is None
    with pytest.raises(ear.WithoutEar):
        ear.transcribe(b"abc")


def test_detects_model_small(tmp_path, monkeypatch):
    (tmp_path / "small").mkdir()
    (tmp_path / "small" / "model.bin").write_bytes(b"x")
    monkeypatch.setenv("WHITE_WHISPER", str(tmp_path))
    assert ear.available() == "small"
