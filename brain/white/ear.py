"""The server's ear: voice to text with faster-whisper (models in /whisper, read only).

The model is loaded on first use and dropped after 10 idle minutes to give the memory back.
No audio is ever stored or logged.
"""

from __future__ import annotations

import os
import tempfile
import threading
import time
from pathlib import Path

MAX_BYTES = 8 * 1024 * 1024
DROP_AFTER_S = 6 * 3600   # reloading the model for each command is slow; better to keep it in memory
_lock = threading.Lock()
_model = None
_last_use = 0.0


class WithoutEar(Exception):
    """There is no Whisper model installed, or it failed."""


def folder() -> Path:
    return Path(os.environ.get("WHITE_WHISPER", "/whisper"))


def available() -> str | None:
    """Name of the best light model available (small, then medium), or None."""
    for n in ("small", "medium"):
        if (folder() / n / "model.bin").is_file():
            return n
    return None


def _load(name: str):
    global _model
    if _model is None:
        from faster_whisper import WhisperModel   # late import: it is heavy
        _model = WhisperModel(str(folder() / name), device="cpu", compute_type="int8", cpu_threads=4)
    return _model


def drop_if_idle() -> None:
    global _model
    with _lock:
        if _model is not None and time.time() - _last_use > DROP_AFTER_S:
            _model = None


def transcribe(audio: bytes, language: str | None = None) -> str:
    global _last_use
    if not audio or len(audio) > MAX_BYTES:
        raise WithoutEar("Empty audio, or too large")
    name = available()
    if name is None:
        raise WithoutEar("There is no Whisper model installed")
    with _lock:
        try:
            m = _load(name)
            with tempfile.NamedTemporaryFile(suffix=".audio") as f:
                f.write(audio)
                f.flush()
                chunks, _ = m.transcribe(f.name, language=language or os.environ.get("WHITE_LANGUAGE", "").strip() or "en", beam_size=1, vad_filter=True,
                                          initial_prompt="Conversation with White, the home assistant.",
                                          no_speech_threshold=0.6, condition_on_previous_text=False)
                text = " ".join(t.text.strip() for t in chunks).strip()
        except WithoutEar:
            raise
        except Exception as e:
            raise WithoutEar(f"Whisper failed: {type(e).__name__}") from e
        _last_use = time.time()
    t = threading.Timer(DROP_AFTER_S + 5, drop_if_idle)
    t.daemon = True
    t.start()
    return text
