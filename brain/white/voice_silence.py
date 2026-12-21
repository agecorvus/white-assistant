"""By voice, White obeys in silence and never reads addresses aloud."""
from __future__ import annotations

import re as _re


_URL = _re.compile(r"https?://\S+|\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?:/\S*)?|\bwww\.\S+", _re.I)


def _without_urls(text: str) -> str:
    t = _URL.sub("", text or "")
    return _re.sub(r"\s{2,}", " ", _re.sub(r"\s+([,.;:])", r"\1", t)).strip(" ,;:")


# Voice commands that, when they go well, are obeyed in silence.
_SILENCE_VOICE = {"camera_turn_on", "open_workshop_pc", "panel", "part",
                 "workshop_view", "workshop_size", "workshop_size_n", "workshop_delete", "workshop_rotate",
                 "workshop_rotate_axis", "workshop_move", "workshop_several", "assemble_project", "camera_turn_off", "camera_size",
                 "open_project", "exploded_open", "exploded_mount", "home_open", "mute",
                 "remove_silence", "screen_stop"}
_FAILURE = _re.compile(r"\b(no|not|error|fail\w*|missing|without|impossible|nothing|cannot|can't)\b", _re.I)
_STAMP_SILENCE = "[silence]"


def _mute(resp, channel: str) -> None:
    """By voice, a command that worked gets no reply. Failures and confirmations do."""
    if channel != "voice":
        resp.text = (resp.text or "").replace(_STAMP_SILENCE, "").strip() or "Done."
        return
    t = (resp.text or "").strip()
    name = resp.via.split(":", 1)[-1]
    if t.startswith(_STAMP_SILENCE) and not resp.pending_items:
        resp.text = ""
    elif name in _SILENCE_VOICE and not resp.pending_items and (t == "Done." or not _FAILURE.search(t)):
        resp.text = ""
    else:
        resp.text = _without_urls(t.replace(_STAMP_SILENCE, ""))
