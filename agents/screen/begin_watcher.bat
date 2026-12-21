@echo off
rem Starts the screen watcher without a console window. To start it with Windows:
rem Win+R -> shell:startup -> put a shortcut to this file there.
cd /d "%~dp0"
start "" pythonw screen_watcher.py --config watcher.env
