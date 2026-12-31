@echo off
rem Runs the radio on Windows. Its settings are in .env. ACE_STEP can be set first, see README.md.
cd /d "%~dp0"
if not defined ACE_STEP for %%I in ("%~dp0..\ACE-Step-1.5") do set "ACE_STEP=%%~fI"
if exist "%ACE_STEP%\.venv\Scripts\python.exe" goto run
echo ACE-Step 1.5 isn't ready in "%ACE_STEP%". Run setup.cmd first.
exit /b 1
:run
"%ACE_STEP%\.venv\Scripts\python.exe" run.py
