#!/usr/bin/env bash
# Abre el panel de White como aplicación a pantalla completa (Fedora).
# Usa Chromium o Chrome en modo aplicación (sin barra del navegador).
# En la fase 4, el agente del PC lo lanzará al decir «White, ábreme el panel».
URL="${WHITE_URL_PANEL:-http://192.168.1.10:8700}"
for nav in chromium-browser chromium google-chrome google-chrome-stable; do
  if command -v "$nav" >/dev/null; then
    exec "$nav" --app="$URL" --start-fullscreen --user-data-dir="$HOME/.config/white-panel"
  fi
done
# Sin Chrome: Firefox en modo quiosco (sale con Alt+F4).
exec firefox --kiosk --new-window "$URL"
