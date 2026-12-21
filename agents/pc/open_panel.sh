#!/usr/bin/env bash
# Opens White's panel as a full-screen app (Linux).
# Uses Chromium or Chrome in app mode (no browser bar).
URL="${WHITE_URL_PANEL:-http://192.168.1.10:8700}"
for browser in chromium-browser chromium google-chrome google-chrome-stable; do
  if command -v "$browser" >/dev/null; then
    exec "$browser" --app="$URL" --start-fullscreen --user-data-dir="$HOME/.config/white-panel"
  fi
done
# Without Chrome: Firefox in kiosk mode (leave with Alt+F4).
exec firefox --kiosk --new-window "$URL"
