""""White" personality: dry wit without skipping safety."""
from types import SimpleNamespace

from white.config import _tone
from white.orchestrator import TONES_PROMPT, prompt_system
from white.panel_settings import TONES


def _cfg(tone):
    return SimpleNamespace(tone=tone, name="White", treatment="Captain")


def test_white_tone_is_valid_and_default(monkeypatch):
    monkeypatch.delenv("WHITE_TONE", raising=False)
    assert _tone() == "white" and "white" in TONES


def test_prompt_white_keeps_safety():
    p = prompt_system(_cfg("white"))
    assert "sarcasm" in p
    assert "confirm" in p and "Never ask for or repeat passwords" in p


def test_other_tones_continue_equal():
    assert "Sober" in prompt_system(_cfg("serious"))
    assert "humor" in prompt_system(_cfg("humor"))
    assert set(TONES_PROMPT) == {"serious", "humor", "white"}
