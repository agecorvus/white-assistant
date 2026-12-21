@echo off
rem Instala White en el escritorio (doble clic). Hace lo mismo que instalar.ps1.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
pause
