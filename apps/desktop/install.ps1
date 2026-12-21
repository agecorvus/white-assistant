# Installs White on the desktop (Windows 11), for the current user (no administrator needed).
#  1. Python 3.12 if missing (winget, for this user only).
#  2. Copies the app to %LOCALAPPDATA%\White\app and creates its venv with the dependencies.
#  3. Creates %APPDATA%\White\desktop.ini (if missing) and keeps the token in the Windows
#     Credential Manager (not in a file).
#  4. Shortcut in the Start menu and at sign-in (pythonw: no black window).
# Run it again to update: it keeps the ini file and the token.
$ErrorActionPreference = "Stop"
$source = $PSScriptRoot
$base = Join-Path $env:LOCALAPPDATA "White"
$app = Join-Path $base "app"
$venv = Join-Path $base "venv"
$conf = Join-Path $env:APPDATA "White"

function Step($t) { Write-Host "`n== $t" -ForegroundColor Cyan }

Step "Python"
$py = $null
foreach ($c in @("py -3.12", "py -3", "python")) {
  try {
    $v = & cmd /c "$c --version 2>&1"
    if ($LASTEXITCODE -eq 0 -and $v -match "Python 3\.(1[0-9])") { $py = $c; break }
  } catch {}
}
if (-not $py) {
  Write-Host "Python 3.10+ not found. Installing it with winget (for your user only)..."
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + $env:Path
  $py = "py -3.12"
}
Write-Host "Using: $py"

Step "Copy the app"
New-Item -ItemType Directory -Force -Path $app, $conf | Out-Null
Copy-Item -Force (Join-Path $source "*.py") $app
Copy-Item -Force -Recurse (Join-Path $source "web") $app
Copy-Item -Force (Join-Path $source "requirements.txt") $app

Step "Environment and dependencies (the first time takes a few minutes)"
if (-not (Test-Path (Join-Path $venv "Scripts\python.exe"))) { & cmd /c "$py -m venv `"$venv`"" }
$vpy = Join-Path $venv "Scripts\python.exe"
& $vpy -m pip install --upgrade pip --quiet
& $vpy -m pip install -r (Join-Path $app "requirements.txt") --quiet
if ($LASTEXITCODE -ne 0) {
  Write-Host "The ear failed to install; installing the minimum (you will be able to type to White)." -ForegroundColor Yellow
  & $vpy -m pip install pywebview keyring --quiet
}

Step "Settings"
$ini = Join-Path $conf "desktop.ini"
if (-not (Test-Path $ini)) {
  Copy-Item (Join-Path $source "desktop.ini.example") $ini
  Write-Host "Created $ini. Set the address of your server (url) and your name in it."
  notepad $ini | Out-Null
}
else { Write-Host "$ini already exists (left as it is)" }

Step "White's token"
& $vpy -c "import sys; sys.path.insert(0, r'$app'); import credential; sys.exit(0 if credential.read() else 1)"
if ($LASTEXITCODE -ne 0) { & $vpy (Join-Path $app "white_desktop.py") --save-token }
else { Write-Host "Already saved." }

Step "Check"
& $vpy (Join-Path $app "white_desktop.py") --try-out

Step "Shortcuts (Start menu and sign-in)"
$pyw = Join-Path $venv "Scripts\pythonw.exe"
$sh = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath("Startup"), [Environment]::GetFolderPath("Programs"))) {
  $l = $sh.CreateShortcut((Join-Path $dir "White.lnk"))
  $l.TargetPath = $pyw
  $l.Arguments = "`"$(Join-Path $app 'white_desktop.py')`""
  $l.WorkingDirectory = $app
  $l.Description = "White on the desktop"
  $l.Save()
}

Step "Start"
Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $pyw } | Stop-Process -Force
Start-Process $pyw -ArgumentList "`"$(Join-Path $app 'white_desktop.py')`"" -WorkingDirectory $app
Write-Host "`nReady. White appears at the bottom right and will start when you sign in." -ForegroundColor Green
Write-Host "Settings: $ini"
