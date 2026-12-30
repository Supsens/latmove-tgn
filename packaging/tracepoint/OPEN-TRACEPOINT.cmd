@echo off
setlocal
cd /d "%~dp0"
if not exist "engine\python.exe" (
    echo Extract the whole ZIP to a local folder before starting Tracepoint.
    pause
    exit /b 1
)
"engine\python.exe" -B -m scripts.tracepoint %*
set "TRACEPOINT_EXIT=%errorlevel%"
if not "%TRACEPOINT_EXIT%"=="0" pause
exit /b %TRACEPOINT_EXIT%
