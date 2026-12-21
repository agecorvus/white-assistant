#!/usr/bin/env bash
# Checks the camera. Read-only, except with --photo, which takes ONE picture to /tmp/white_camera.jpg.
# Usage: bash scripts/hardware/check_camera.sh [--photo] [/dev/video0]
set -u
good() { echo "  [ok] $*"; }
bad()  { echo "  [--] $*"; }
photo=0; device=/dev/video0; output=/tmp/white_camera.jpg
for a in "$@"; do case "$a" in --photo) photo=1 ;; /dev/*) device="$a" ;; esac; done

echo "1) Video devices"
if ls /dev/video* >/dev/null 2>&1; then good "$(ls /dev/video* | tr '\n' ' ')"
else bad "no /dev/video*: is the camera plugged into this machine?"; fi

echo "2) USB"
if command -v lsusb >/dev/null; then lsusb | grep -iE 'camera|webcam|logitech|video' | sed 's/^/     /' || bad "no USB camera in sight"
else bad "lsusb is not installed"; fi

if [ "$photo" = 1 ]; then
  echo "3) A test picture ($device)"
  if command -v ffmpeg >/dev/null; then
    ffmpeg -loglevel error -y -f v4l2 -i "$device" -frames:v 1 "$output" && good "saved: open $output, then delete it"
  elif command -v fswebcam >/dev/null; then
    fswebcam -q --no-banner "$device" "$output" && good "saved: open $output, then delete it"
  else bad "neither ffmpeg nor fswebcam is installed"; fi
fi
