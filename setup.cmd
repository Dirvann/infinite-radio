@echo off
rem Installs what the radio needs on Windows. setup.cmd --check only looks.
cd /d "%~dp0"
where uv >nul 2>nul
if errorlevel 1 (
  echo First install uv, then open a new terminal and run setup.cmd again:
  echo   winget install astral-sh.uv
  exit /b 1
)
uv run --no-project --python 3.12 setup.py %*
