@echo off
rem Instala el agente de White en Windows: copia a C:\WhiteAgente y lo arranca al iniciar sesion.
rem Requisitos: Python 3 instalado. Ejecuta este .bat desde esta carpeta (clic derecho > Ejecutar como administrador).
if not exist "%~dp0agent.env" (
  echo Falta agent.env: copia agent.env.example a agent.env y rellena AGENT_TOKEN y EQUIPO.
  exit /b 1
)
mkdir C:\WhiteAgente 2>nul
copy /Y "%~dp0agent_windows.py" C:\WhiteAgente\ >nul
copy /Y "%~dp0agent.env" C:\WhiteAgente\ >nul
icacls C:\WhiteAgente\agent.env /inheritance:r /grant:r "%USERNAME%:R" SYSTEM:R >nul
schtasks /Create /F /TN WhiteAgente /SC ONLOGON /RL HIGHEST /TR "pythonw C:\WhiteAgente\windows_agent.py --config C:\WhiteAgente\agent.env"
schtasks /Run /TN WhiteAgente
echo Listo. En el panel el equipo deberia salir con agente en unos minutos.
