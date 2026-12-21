@echo off
rem Portable White: opened from the USB stick, nothing is installed on this computer.
rem The first time it asks for the token and a White password; after that only the password.
title White (portable)
chcp 65001 >nul
set "WHITE_USB=%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "HF_HOME=%~dp0data\models"
if not exist "%~dp0data\desktop.ini" copy "%~dp0app\desktop.ini.example" "%~dp0data\desktop.ini" >nul 2>&1
"%~dp0python\python.exe" "%~dp0app\white_desktop.py" --portable
if errorlevel 1 pause
