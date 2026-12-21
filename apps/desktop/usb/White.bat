@echo off
rem White portátil: se abre desde el USB, sin instalar nada en este ordenador.
rem La primera vez pide el token y la contraseña de White; luego solo la contraseña.
title White (portátil)
chcp 65001 >nul
set "WHITE_USB=%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "HF_HOME=%~dp0datos\modelos"
if not exist "%~dp0datos\desktop.ini" copy "%~dp0app\desktop.ini.example" "%~dp0datos\desktop.ini" >nul 2>&1
"%~dp0python\python.exe" "%~dp0app\white_desktop.py" --portatil
if errorlevel 1 pause
