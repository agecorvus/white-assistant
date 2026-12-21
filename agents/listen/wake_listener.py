#!/usr/bin/env python3
"""Minimal program for when White is off: it only recognises the wake phrase.

With White off there is no voice, no watching and no AI: only this program, which listens to the
microphone and waits for one thing, the wake word "White" (fallback while there is no model for
it: "wake up" / "White, wake up"). When it hears it, it asks the brain for
`POST /api/white/status {"status": "on"}` with the token and goes back to sleep.

Detector (whichever is available, from most to least real):
  - openWakeWord (if installed and LISTEN_MODEL points to a model): real audio.
  - --text: reads lines of text from stdin and looks for the phrase.
  - --now: a button; turns White on once and exits (in case there is no trained model yet).

By default everything is a SIMULATION; pass --real to actually turn White on.

Standard library only (openWakeWord is optional). It never stores audio.
Configuration in its own .env (--config), never in the repository.
"""

import argparse
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request

# Main wake word: "White" (in audio openWakeWord detects it with the "white" model; in text mode,
# the bare word). The rest are fallbacks until that trained model exists.
WORD = ("white", "ok white", "hey white", "hello white")
FALLBACK = ("wake up", "white wake up", "wake up white")
PHRASES = WORD + FALLBACK


def normalize(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", " ", t).strip()


def is_wake_phrase(text: str) -> bool:
    """True only if the text IS the wake phrase (nothing else, no noise)."""
    t = " ".join(normalize(text).split())
    return t in PHRASES


def read_config(path: str | None) -> dict:
    cfg = {"URL": "http://192.168.1.10:8700", "TOKEN": "", "MODEL": ""}
    if path and os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1)
                cfg[k.replace("LISTEN_", "")] = v.strip().strip("'\"")
    return cfg


def turn_on(cfg: dict, simulation: bool = True) -> bool:
    """Asks the brain to turn on. In a simulation it only says so and does not touch the brain."""
    if simulation:
        print("[simulation] would turn White on (POST /api/white/status on)")
        return True
    req = urllib.request.Request(
        cfg["URL"].rstrip("/") + "/api/white/status",
        data=json.dumps({"status": "on"}).encode(),
        headers={"Authorization": f"Bearer {cfg['TOKEN']}", "Content-Type": "application/json"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status == 200
    except OSError as e:
        print(f"I couldn't turn White on: {e}", file=sys.stderr)
        return False


def listen_to_text(lines, cfg, simulation=True) -> int:
    """Text mode: counts how many times it turns White on. Anything else is ignored."""
    times = 0
    for line in lines:
        if is_wake_phrase(line) and turn_on(cfg, simulation):
            times += 1
    return times


def listen_to_audio(cfg, simulation=True):  # pragma: no cover  (needs a microphone)
    try:
        import numpy as np
        import pyaudio
        from openwakeword.model import Model
    except ImportError:
        sys.exit("openWakeWord/pyaudio is missing; use --text or --now meanwhile.")
    if not cfg["MODEL"]:
        sys.exit('LISTEN_MODEL is missing (openWakeWord model for "White"); use --text or --now.')
    model = Model(wakeword_models=[cfg["MODEL"]])
    p = pyaudio.PyAudio()
    flow = p.open(rate=16000, channels=1, format=pyaudio.paInt16, input=True, frames_per_buffer=1280)
    while True:
        chunk = np.frombuffer(flow.read(1280, exception_on_overflow=False), dtype=np.int16)
        if any(v > 0.6 for v in model.predict(chunk).values()):
            if turn_on(cfg, simulation):
                time.sleep(5)      # don't repeat straight away


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config")
    ap.add_argument("--real", action="store_true", help="really turn White on (by default, a simulation)")
    ap.add_argument("--text", action="store_true", help="read the phrase from stdin instead of the microphone")
    ap.add_argument("--now", action="store_true", help="button: turn White on once and exit")
    a = ap.parse_args()
    cfg, sim = read_config(a.config), not a.real
    if a.now:
        sys.exit(0 if turn_on(cfg, sim) else 1)
    if a.text:
        listen_to_text(sys.stdin, cfg, sim)
    else:
        listen_to_audio(cfg, sim)


if __name__ == "__main__":
    main()
