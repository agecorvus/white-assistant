# Instala White en el escritorio (Windows 11), para el usuario actual (sin administrador).
#  1. Python 3.12 si no está (winget, solo para este usuario).
#  2. Copia la app a %LOCALAPPDATA%\White\app y crea su entorno (venv) con las dependencias.
#  3. Crea %APPDATA%\White\desktop.ini (si no existe) y guarda el token en el
#     Administrador de credenciales de Windows (no en un fichero).
#  4. Acceso directo en Inicio y en el arranque de sesión (pythonw: sin ventana negra).
# Se puede repetir para actualizar: conserva el ini y el token.
$ErrorActionPreference = "Stop"
$origen = $PSScriptRoot
$base = Join-Path $env:LOCALAPPDATA "White"
$app = Join-Path $base "app"
$venv = Join-Path $base "venv"
$conf = Join-Path $env:APPDATA "White"

function Paso($t) { Write-Host "`n== $t" -ForegroundColor Cyan }

Paso "Python"
$py = $null
foreach ($c in @("py -3.12", "py -3", "python")) {
  try {
    $v = & cmd /c "$c --version 2>&1"
    if ($LASTEXITCODE -eq 0 -and $v -match "Python 3\.(1[0-9])") { $py = $c; break }
  } catch {}
}
if (-not $py) {
  Write-Host "No hay Python 3.10+. Lo instalo con winget (solo para tu usuario)…"
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + $env:Path
  $py = "py -3.12"
}
Write-Host "Uso: $py"

Paso "Copiar la app"
New-Item -ItemType Directory -Force -Path $app, $conf | Out-Null
Copy-Item -Force (Join-Path $origen "*.py") $app
Copy-Item -Force -Recurse (Join-Path $origen "web") $app
Copy-Item -Force (Join-Path $origen "requirements.txt") $app

Paso "Entorno y dependencias (la primera vez tarda unos minutos)"
if (-not (Test-Path (Join-Path $venv "Scripts\python.exe"))) { & cmd /c "$py -m venv `"$venv`"" }
$vpy = Join-Path $venv "Scripts\python.exe"
& $vpy -m pip install --upgrade pip --quiet
& $vpy -m pip install -r (Join-Path $app "requirements.txt") --quiet
if ($LASTEXITCODE -ne 0) {
  Write-Host "Falló algo del oído; instalo lo mínimo (se podrá escribir a White)." -ForegroundColor Yellow
  & $vpy -m pip install pywebview keyring --quiet
}

Paso "Configuración"
$ini = Join-Path $conf "desktop.ini"
if (-not (Test-Path $ini)) { Copy-Item (Join-Path $origen "desktop.ini.example") $ini; Write-Host "Creado $ini" }
else { Write-Host "Ya existía $ini (no lo toco)" }

Paso "Token de White"
& $vpy -c "import sys; sys.path.insert(0, r'$app'); import credencial; sys.exit(0 if credencial.leer() else 1)"
if ($LASTEXITCODE -ne 0) { & $vpy (Join-Path $app "white_desktop.py") --guardar-token }
else { Write-Host "Ya estaba guardado." }

Paso "Comprobar"
& $vpy (Join-Path $app "white_desktop.py") --probar

Paso "Accesos directos (Inicio y arranque de sesión)"
$pyw = Join-Path $venv "Scripts\pythonw.exe"
$sh = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath("Startup"), [Environment]::GetFolderPath("Programs"))) {
  $l = $sh.CreateShortcut((Join-Path $dir "White.lnk"))
  $l.TargetPath = $pyw
  $l.Arguments = "`"$(Join-Path $app 'white_desktop.py')`""
  $l.WorkingDirectory = $app
  $l.Description = "White en el escritorio"
  $l.Save()
}

Paso "Arrancar"
Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $pyw } | Stop-Process -Force
Start-Process $pyw -ArgumentList "`"$(Join-Path $app 'white_desktop.py')`"" -WorkingDirectory $app
Write-Host "`nListo. White aparece abajo a la derecha y arrancará solo al iniciar sesión." -ForegroundColor Green
Write-Host "Configuración: $ini"
