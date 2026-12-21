@echo off
rem Installs the White agent on Windows: copies it to C:\WhiteAgent and starts it at logon.
rem Needs Python 3. Run this .bat from this folder (right click > Run as administrator).
if not exist "%~dp0agent.env" (
  echo agent.env is missing: copy agent.env.example to agent.env and fill in AGENT_TOKEN and MACHINE.
  exit /b 1
)
mkdir C:\WhiteAgent 2>nul
copy /Y "%~dp0windows_agent.py" C:\WhiteAgent\ >nul
copy /Y "%~dp0agent.env" C:\WhiteAgent\ >nul
icacls C:\WhiteAgent\agent.env /inheritance:r /grant:r "%USERNAME%:R" SYSTEM:R >nul
schtasks /Create /F /TN WhiteAgent /SC ONLOGON /RL HIGHEST /TR "pythonw C:\WhiteAgent\windows_agent.py --config C:\WhiteAgent\agent.env"
schtasks /Run /TN WhiteAgent
echo Done. The machine should show up in the panel with an agent in a few minutes.
