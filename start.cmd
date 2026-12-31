@echo off
rem Runs the radio on Windows. RADIO_HOST, RADIO_PORT and ACE_STEP can be set first, see README.md.
cd /d "%~dp0"
if not defined ACE_STEP for %%I in ("%~dp0..\ACE-Step-1.5") do set "ACE_STEP=%%~fI"
if not defined RADIO_HOST set "RADIO_HOST=127.0.0.1"
if not defined RADIO_PORT set "RADIO_PORT=10201"
if exist "%ACE_STEP%\.venv\Scripts\python.exe" goto run
echo ACE-Step 1.5 isn't ready in "%ACE_STEP%". Run setup.cmd first.
exit /b 1
:run
"%ACE_STEP%\.venv\Scripts\python.exe" -m uvicorn server:app --host %RADIO_HOST% --port %RADIO_PORT% --no-access-log
