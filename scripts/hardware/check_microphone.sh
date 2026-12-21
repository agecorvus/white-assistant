#!/usr/bin/env bash
# Checks the microphone. Read-only, except with --record, which records 3 s to /tmp/white_mic.wav.
# Usage: bash scripts/hardware/check_microphone.sh [--record]
set -u
good() { echo "  [ok] $*"; }
bad()  { echo "  [--] $*"; }

echo "1) USB"
if command -v lsusb >/dev/null; then lsusb | grep -iE 'audio|mic|speak|jabra|anker|blue|logitech|conference' | sed 's/^/     /' || bad "no USB microphone in sight"
else bad "lsusb is not installed"; fi

echo "2) Capture devices (/dev/snd)"
if ls /dev/snd/pcm*c >/dev/null 2>&1; then good "$(ls /dev/snd | grep -E 'pcm.*c$' | tr '\n' ' ')"
else bad "there are none"; fi

echo "3) ALSA"
if command -v arecord >/dev/null; then arecord -l 2>&1 | sed 's/^/     /'
else bad "arecord is not installed (package alsa-utils)"; fi

if [ "${1:-}" = "--record" ]; then
  echo "4) Recording for 3 s: say something"
  if command -v arecord >/dev/null; then
    arecord -q -d 3 -f S16_LE -r 16000 -c 1 /tmp/white_mic.wav && good "listen to it with: aplay /tmp/white_mic.wav"
  else bad "impossible without arecord"; fi
fi
