@echo off
rem Arranca el vigía de pantalla sin ventana de consola. Para que arranque con Windows:
rem Win+R → shell:startup → pega ahí un acceso directo a este fichero.
cd /d "%~dp0"
start "" pythonw screen_watcher.py --config watcher.env
