# Abre el panel de White como aplicación a pantalla completa (Windows 11).
# Edge en modo aplicación: sin barra del navegador. Sale con Alt+F4.
$url = if ($env:WHITE_URL_PANEL) { $env:WHITE_URL_PANEL } else { "http://192.168.1.10:8700" }
$perfil = Join-Path $env:LOCALAPPDATA "WhitePanel"
Start-Process "msedge.exe" -ArgumentList "--app=$url", "--start-fullscreen", "--user-data-dir=$perfil"
