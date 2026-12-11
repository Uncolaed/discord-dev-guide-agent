@echo off
rem Build everything the agent needs, in order. Safe to re-run.
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo No virtualenv. Run: uv venv -p 3.11 ^&^& uv sync
  exit /b 1
)
set "PYTHONPATH=%CD%\src"

if not exist "data\discord-api-docs" (
  echo == corpus ==
  git clone --depth 1 https://github.com/discord/discord-api-docs.git data\discord-api-docs
  if errorlevel 1 exit /b 1
)

for %%S in (build_manifest clean_report chunk_report embed_check build_index retrieval_samples) do (
  echo == %%S ==
  ".venv\Scripts\python.exe" "scripts\%%S.py"
  if errorlevel 1 exit /b 1
)

echo.
echo Ready. Run ask.bat
