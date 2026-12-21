#!/usr/bin/env bash
# Checks the speaker. Read-only, except with --play, which plays a short tone.
# Usage: bash scripts/hardware/check_speaker.sh [--play]
set -u
good() { echo "  [ok] $*"; }
bad()  { echo "  [--] $*"; }

echo "1) Playback cards"
if command -v aplay >/dev/null; then aplay -l 2>&1 | sed 's/^/     /'
else bad "aplay is not installed (package alsa-utils)"; fi

echo "2) Volume"
if command -v amixer >/dev/null; then amixer sget Master 2>&1 | tail -n 3 | sed 's/^/     /'
else bad "amixer is not installed: use the system's sound settings"; fi

if [ "${1:-}" = "--play" ]; then
  echo "3) Test tone (2 s; start with a low volume)"
  if command -v aplay >/dev/null && command -v python3 >/dev/null; then
    python3 - <<'PY' | aplay -q -t raw -f S16_LE -r 16000 -c 1 && good "tone sent: did you hear it?"
import math, struct, sys
sys.stdout.buffer.write(b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * 440 * i / 16000))) for i in range(32000)))
PY
  else bad "aplay and python3 are needed"; fi
fi
