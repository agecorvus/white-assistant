"""White's voice, generated on the server (ElevenLabs, Kokoro or Piper).

The browser voice fails on the iPhone after using the microphone; a normal audio file
does not. The panel asks for the WAV here and plays it; with no voice installed, the
panel goes back to the browser's. The model is mounted read-only (/voice).
"""

from __future__ import annotations

import hashlib
import json
import os
import io
import threading
import time
import urllib.error
import urllib.request
import wave
from collections import OrderedDict
from pathlib import Path

from . import mask

MAX_TEXT = 700
_cache: OrderedDict[str, bytes] = OrderedDict()
_lock = threading.Lock()   # one sentence at a time: Piper is heavy


_model_loaded = None   # (path, PiperVoice): loading the model takes ~2 s, done once


def language() -> str:
    """Two-letter language of the voice (WHITE_LANGUAGE in .env, English by default)."""
    return (os.environ.get("WHITE_LANGUAGE", "").strip() or "en")[:2].lower()


def _setting():
    """Natural pace. In models with several speakers, WHITE_VOICE_SPEAKER picks one."""
    try:
        from piper_tts import SynthesisConfig
    except ImportError:
        from piper import SynthesisConfig
    speaker = os.environ.get("WHITE_VOICE_SPEAKER", "").strip()
    extra = {"speaker_id": int(speaker)} if speaker.isdigit() else {}
    return SynthesisConfig(length_scale=1.05, noise_scale=0.6, noise_w_scale=0.7, **extra)


class WithoutVoice(Exception):
    pass


# ---------- ElevenLabs (optional) ---------- With ELEVENLABS_API_KEY in .env, the voice comes from
# ElevenLabs (much more natural than Piper). The text of each answer is sent to ElevenLabs; the key
# never leaves the server. If it fails (no network, quota used up, voice not found), Piper is used
# so White is never left without a voice.
ELEVEN_VOICE_BY_DEFAULT = "EXAVITQu4vr4xnSDxMaL"   # "Sarah", a premade voice; change it with the change_voice tool or with ELEVENLABS_VOICE_ID
# Known premade voices (name -> voice_id) for change_voice.
ELEVEN_VOICES = {
    "sarah": "EXAVITQu4vr4xnSDxMaL", "matilda": "XrExE9andKIg1WjnnlVkGX",
    "alice": "Xb7hH8MSUJpSbSDYk0k2", "lily": "pFZP5JQG7iQjIQuC4Bku",
    "rachel": "21m00Tcm4TlvDq8ikWAM", "jessica": "cgSgspJ2msm6clMCkdW9",
}
ELEVEN_MODEL = "eleven_multilingual_v2"   # the most natural one; ELEVENLABS_MODEL=eleven_flash_v2_5 if you prefer speed (sounds flatter)
ELEVEN_RATE = 22050
ELEVEN_SPEED = 1.05   # 1.0 is normal; ElevenLabs accepts 0.7 to 1.2 (faster sounds robotic)
_eleven_down_until = 0.0   # after a failure it does not insist for a while (Piper is used)


# Voice check: which voice was heard last and how many times it changed without anyone asking.
_verif = {"fingerprint": None, "changes": 0, "last_change": None, "reason": "", "phrases": 0}


def _note_voice(fingerprint: str, reason: str = "") -> str:
    """Notes the voice used. If it differs from the previous one (e.g. ElevenLabs drops to Piper), it warns in the log."""
    import logging
    import time
    previous = _verif["fingerprint"]
    _verif["phrases"] += 1
    if previous is not None and previous != fingerprint:
        _verif["changes"] += 1
        _verif["last_change"] = time.strftime("%Y-%m-%d %H:%M:%S")
        _verif["reason"] = reason or "another voice"
        logging.getLogger("white.voice").warning("VOICE CHANGE: %s -> %s (%s)", previous, fingerprint, _verif["reason"])
    _verif["fingerprint"] = fingerprint
    return fingerprint


def status_voice() -> dict:
    """For the panel and /api/voice/status: expected voice, voice heard and unexpected changes."""
    expected = _fingerprint_eleven() if uses_elevenlabs() else None
    current = _verif["fingerprint"]
    return {"expected": expected, "current": current, "changes": _verif["changes"],
            "last_change": _verif["last_change"], "reason": _verif["reason"], "phrases": _verif["phrases"],
            "coincide": expected is None or current is None or current == expected}


def _file_voice() -> Path:
    return Path(os.environ.get("WHITE_DATA", "/data")) / "voice_eleven.txt"


def _voice_eleven() -> str:
    """Voice in use: the one chosen by voice (data file), else the .env one, else the default."""
    try:
        v = _file_voice().read_text().strip()
        if v:
            return v
    except OSError:
        pass
    return os.environ.get("ELEVENLABS_VOICE_ID", "").strip() or ELEVEN_VOICE_BY_DEFAULT


def _fingerprint_eleven() -> str:
    voice = _voice_eleven()
    model = os.environ.get("ELEVENLABS_MODEL", "").strip() or ELEVEN_MODEL
    return f"e:{voice}:{model}:v{ELEVEN_SPEED}"


def uses_elevenlabs() -> bool:
    return bool(os.environ.get("ELEVENLABS_API_KEY", "").strip())


def _pcm_to_wav(pcm: bytes, rate: int = ELEVEN_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def _elevenlabs(text: str) -> bytes:
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    voice = _voice_eleven()
    model = os.environ.get("ELEVENLABS_MODEL", "").strip() or ELEVEN_MODEL
    body = json.dumps({
        "text": mask.mask(text), "model_id": model, "language_code": language(),
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.8, "style": 0.2, "use_speaker_boost": True, "speed": ELEVEN_SPEED},
    }).encode()
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=pcm_{ELEVEN_RATE}", body,
        {"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/pcm"})
    with urllib.request.urlopen(req, timeout=15) as r:
        pcm = r.read()
    if len(pcm) < 1000:
        raise ValueError("empty audio")
    return _pcm_to_wav(pcm)


def _raise_volume(wav: bytes, peak: float = 0.97, cap_gain: float = 6.0) -> bytes:
    """Raises the volume of the 16-bit WAV almost to the maximum without clipping (ElevenLabs sounds quiet)."""
    import array
    try:
        with wave.open(io.BytesIO(wav)) as r:
            par, frames = r.getparams(), r.readframes(r.getnframes())
        if par.sampwidth != 2:
            return wav
        a = array.array("h")
        a.frombytes(frames)
        m = max((abs(x) for x in a), default=0)
        if m < 200:
            return wav
        g = min(cap_gain, peak * 32767 / m)
        if g < 1.15:
            return wav
        a = array.array("h", (max(-32768, min(32767, int(x * g))) for x in a))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(par.nchannels); w.setsampwidth(2); w.setframerate(par.framerate)
            w.writeframes(a.tobytes())
        return buf.getvalue()
    except Exception:
        return wav


def _voice(path: Path, text: str) -> bytes:
    global _model_loaded
    if _model_loaded is None or _model_loaded[0] != path:
        try:
            from piper_tts import PiperVoice
        except ImportError:
            from piper import PiperVoice
        _model_loaded = (path, PiperVoice.load(str(path)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        _model_loaded[1].synthesize_wav(text, w, syn_config=_setting())
    return buf.getvalue()


_kokoro = None


def _kokoro_files() -> tuple[Path, Path] | None:
    folder = Path(os.environ.get("WHITE_VOICE", "/voice"))
    m, v = folder / "kokoro.onnx", folder / "voices.bin"
    return (m, v) if m.is_file() and v.is_file() and os.environ.get("WHITE_VOICE_MOTOR", "kokoro") == "kokoro" else None


def _voice_kokoro(text: str) -> bytes:
    """Natural local voice (Kokoro, no API and no cost). af_heart by default; WHITE_KOKORO_VOICE changes it."""
    global _kokoro
    files = _kokoro_files()
    if files is None:
        raise WithoutVoice("Kokoro not installed")
    if _kokoro is None:
        from kokoro_onnx import Kokoro
        _kokoro = Kokoro(str(files[0]), str(files[1]))
    import numpy as np
    samples, rate = _kokoro.create(text, voice=os.environ.get("WHITE_KOKORO_VOICE", "af_heart"),
                                     speed=float(os.environ.get("WHITE_KOKORO_SPEED", "1.05")), lang=os.environ.get("WHITE_KOKORO_LANG", "en-us"))
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    return _pcm_to_wav(pcm, rate)


def _folder_cache() -> Path:
    """ElevenLabs sentences already paid for (only the audio is stored, never the key)."""
    return Path(os.environ.get("WHITE_DATA", "/data")) / "voice_cache"


def _from_disk(key: str) -> bytes | None:
    try:
        f = _folder_cache() / f"{key}.wav"
        return f.read_bytes() if f.is_file() else None
    except OSError:
        return None


def _to_disk(key: str, data: bytes) -> None:
    try:
        c = _folder_cache()
        c.mkdir(parents=True, exist_ok=True)
        if len(list(c.glob("*.wav"))) < 2000:   # cap: ~100 MB
            (c / f"{key}.wav").write_bytes(data)
    except OSError:
        pass


def model() -> Path | None:
    """The Piper model: WHITE_PIPER_MODEL, or any .onnx in the voice folder (its .onnx.json goes next to it)."""
    folder = Path(os.environ.get("WHITE_VOICE", "/voice"))
    chosen = os.environ.get("WHITE_PIPER_MODEL", "").strip()
    if chosen:
        return folder / chosen if (folder / chosen).is_file() else None
    found = sorted(p for p in folder.glob("*.onnx") if p.name != "kokoro.onnx")
    return found[0] if found else None


class _WithoutBudget(Exception):
    pass


_spending_eleven = {"day": "", "n": 0}


def _budget_eleven(n: int) -> bool:
    """Daily cap of new characters for ElevenLabs (ELEVENLABS_CHARACTERS_DAY, 0 = no cap, the default)."""
    import os, time
    cap = int(os.environ.get("ELEVENLABS_CHARACTERS_DAY", "0") or 0)
    today = time.strftime("%Y-%m-%d")
    if _spending_eleven["day"] != today:
        _spending_eleven.update(day=today, n=0)
    if cap and _spending_eleven["n"] + n > cap:
        return False
    _spending_eleven["n"] += n
    return True


def _piper(text: str) -> bytes:
    """Local voice without ElevenLabs (when the daily cap is used up)."""
    global _eleven_down_until
    import time
    previous = _eleven_down_until
    _eleven_down_until = time.time() + 1
    try:
        return synthesize(text)
    finally:
        _eleven_down_until = previous


def synthesize(text: str) -> bytes:
    """WAV with `text` spoken aloud. WithoutVoice if neither Piper nor the model is there."""
    text = " ".join(str(text).split())[:MAX_TEXT]
    if not text:
        raise WithoutVoice("Empty text")
    global _eleven_down_until
    import time
    eleven = uses_elevenlabs() and time.time() >= _eleven_down_until
    fingerprint = (_fingerprint_eleven() if eleven else "p") + ":"   # voice and model are part of the key: another voice does not reuse old audio
    key = hashlib.sha256((fingerprint + text).encode()).hexdigest()
    if key in _cache:
        _cache.move_to_end(key)
        _note_voice(fingerprint.rstrip(":"))
        return _cache[key]
    if eleven:
        try:
            data = _from_disk(key)
            if data is None:   # new sentence: paid once and stored; repeated ones are free
                if not _budget_eleven(len(text)):   # daily character cap: the rest is spoken by Piper
                    raise _WithoutBudget()
                try:
                    data = _elevenlabs(text)
                except Exception:   # a stray failure does not change the voice: a second attempt before dropping to Piper
                    time.sleep(0.3)
                    data = _elevenlabs(text)
                _to_disk(key, data)
            data = _raise_volume(data)   # the original audio goes to disk; the volume is raised when serving it
            _cache[key] = data
            while len(_cache) > 20:
                _cache.popitem(last=False)
            _note_voice(fingerprint.rstrip(":"))
            return data
        except _WithoutBudget:
            _verif["reason"] = "ElevenLabs daily cap"
            return _piper(text)
        except Exception as e:   # no network, quota, key or bad voice: Piper, and no insisting for 20 s
            _eleven_down_until = time.time() + 20
            import logging
            logging.getLogger("white.voice").warning("ElevenLabs failed (%s): using Piper", type(e).__name__)
            _verif["reason"] = f"ElevenLabs failed ({type(e).__name__})"
            return synthesize(text)
    m = model()
    if m is None and _kokoro_files() is None:
        raise WithoutVoice("No voice installed")
    with _lock:
        try:
            try:
                data = _voice_kokoro(text) if _kokoro_files() else _voice(m, text)
            except Exception as e:   # Kokoro broken: Piper
                if m is None:
                    raise
                import logging
                logging.getLogger("white.voice").warning("Kokoro failed (%s): using Piper", type(e).__name__)
                data = _voice(m, text)
        except Exception as e:   # Piper or the model broken: the panel goes back to the browser voice
            raise WithoutVoice(f"Piper failed: {type(e).__name__}") from e
    _cache[key] = data
    while len(_cache) > 20:
        _cache.popitem(last=False)
    _note_voice("kokoro" if _kokoro_files() else "piper", _verif["reason"] or "local voice")
    return data
