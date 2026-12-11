@echo off
rem Run the agent in a terminal: ask.bat
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo No virtualenv. Run: uv venv -p 3.11 ^&^& uv sync
  exit /b 1
)
set "PYTHONPATH=%CD%\src"
".venv\Scripts\python.exe" -m agent.cli %*
