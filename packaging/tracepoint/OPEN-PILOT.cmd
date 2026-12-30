@echo off
setlocal
set "TRACEPOINT_REQUIRE_PILOT=1"
cd /d "%~dp0"
if not exist "engine\python.exe" (
    echo Extract the whole ZIP to a local folder before starting Tracepoint.
    exit /b 1
)
if "%~1"=="" (
    echo Example: OPEN-PILOT.cmd --pilot-dir "%%LOCALAPPDATA%%\TracepointPilot" --accept-sanitized-input
    echo Read PILOT-README.txt before using this private passive pilot.
    exit /b 2
)
"engine\python.exe" -B -m scripts.tracepoint %*
exit /b %errorlevel%
