@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Missing project Python environment. This optional research CLI needs the source workspace. 1>&2
    exit /b 1
)
if "%~1"=="" (
    ".venv\Scripts\python.exe" -B -m scripts.tracepoint_shadow_score --demo
) else (
    ".venv\Scripts\python.exe" -B -m scripts.tracepoint_shadow_score %*
)
exit /b %errorlevel%
