# Opens White's panel as a full-screen app (Windows 11).
# Edge in app mode: no browser bar. Leave with Alt+F4.
$url = if ($env:WHITE_URL_PANEL) { $env:WHITE_URL_PANEL } else { "http://192.168.1.10:8700" }
$userProfile = Join-Path $env:LOCALAPPDATA "WhitePanel"
Start-Process "msedge.exe" -ArgumentList "--app=$url", "--start-fullscreen", "--user-data-dir=$userProfile"
