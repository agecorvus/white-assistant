"""White's own voice (ElevenLabs): choosing another one without touching .env."""

import re
from pathlib import Path

from ..undo import recipe
from .base import Result, tool

_ID = re.compile(r"^[A-Za-z0-9]{15,30}$")


def _voices() -> dict:
    from ..server_voice import ELEVEN_VOICES  # late import
    return ELEVEN_VOICES


def _file(ctx) -> Path:
    return Path(ctx.cfg.dir_data) / "voice_eleven.txt"


def _resolve(voice: str) -> str | None:
    v = (voice or "").strip()
    by_name = _voices().get(v.lower())
    if by_name:
        return by_name
    return v if _ID.match(v) else None


@tool("list_voices",
             "Says which voices White can use and which one it has now.")
def list_voices(ctx, params) -> Result:
    try:
        current = _file(ctx).read_text().strip()
    except OSError:
        current = ""
    names = ", ".join(_voices())
    return Result(f"I can use these voices: {names}. "
                     f"{'Now I am using the one chosen by hand.' if current else 'Now I am using the default voice.'}",
                     {"voices": list(_voices()), "personalizada": bool(current)})


@tool("change_voice",
             "Changes White's ElevenLabs voice. Accepts a name (sarah, matilda, alice, lily, "
             "rachel, jessica) or an ElevenLabs voice_id.",
             parameters={"voice": {"type": "string", "description": "Name of the voice or voice_id"}},
             required=["voice"], confirm=True, control=True,
             summary=lambda p: f"Change my voice to \"{p.get('voice', '?')}\"")
def change_voice(ctx, params) -> Result:
    voice = _resolve(str(params.get("voice", "")))
    if not voice:
        return Result(f"I don't know that voice. Try: {', '.join(_voices())}.", {}, ok=False)
    f = _file(ctx)
    try:
        prior = f.read_text().strip()
    except OSError:
        prior = ""
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(voice + "\n")
    return Result("Done, I have another voice. You will notice in the next thing I say.",
                     {"voice": voice, "undo": recipe("voice_previous", {"prior": prior},
                                                      "my voice goes back to the previous one")})
