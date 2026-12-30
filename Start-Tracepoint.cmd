@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Project dependencies are missing. Install uv and run uv sync from this folder.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m scripts.tracepoint %*
set "TRACEPOINT_EXIT=%errorlevel%"
if not "%TRACEPOINT_EXIT%"=="0" pause
exit /b %TRACEPOINT_EXIT%
