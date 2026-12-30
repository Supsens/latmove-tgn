@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist "engine\python.exe" (
    echo Extract the complete Tracepoint package to a local folder first. 1>&2
    exit /b 1
)
if "%~1"=="" (
    "engine\python.exe" -B -m scripts.tracepoint_shadow_score --demo
) else (
    "engine\python.exe" -B -m scripts.tracepoint_shadow_score %*
)
exit /b %errorlevel%
