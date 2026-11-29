@echo off
setlocal
set "TRACEPOINT_REQUIRE_PILOT=1"
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Project dependencies are missing. Run uv sync from this folder.
    exit /b 1
)
if "%~1"=="" (
    echo Example: Start-Tracepoint-Pilot.cmd --pilot-dir "%%LOCALAPPDATA%%\TracepointPilot" --accept-sanitized-input
    exit /b 2
)
".venv\Scripts\python.exe" -m scripts.tracepoint %*
exit /b %errorlevel%
