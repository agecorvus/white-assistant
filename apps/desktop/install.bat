@echo off
rem Installs White on the desktop (double click). It runs install.ps1.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
pause
