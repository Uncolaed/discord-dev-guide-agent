@echo off
rem Serve the agent over HTTP: api.bat  then open http://127.0.0.1:8000
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo No virtualenv. Run: uv venv -p 3.11 ^&^& uv sync
  exit /b 1
)
set "PYTHONPATH=%CD%\src"
".venv\Scripts\python.exe" -m agent.serve %*
