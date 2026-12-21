"""The operating system's own voice, for when the web view has none in your language."""

from __future__ import annotations

import platform
import re
import shutil
import subprocess


def say_system(text: str, language: str = "en-US") -> None:
    """The text goes through stdin or as an argument (no shell): no command can sneak in."""
    if not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z]{2})?", language):
        language = "en-US"
    short = language.split("-")[0]
    if platform.system() == "Windows":
        ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              f"try {{ $s.SelectVoiceByHints('Male', 'Adult', 0, [Globalization.CultureInfo]'{language}') }} catch {{}}; "
              "$s.Rate = 0; $s.Speak([Console]::In.ReadToEnd())")
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], input=text, text=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=120)
    elif shutil.which("spd-say"):
        subprocess.run(["spd-say", "-w", "-l", short, "-t", "male1", "--", text], timeout=120)
    elif shutil.which("espeak-ng"):
        subprocess.run(["espeak-ng", "-v", short, "--", text], timeout=120)
