@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Missing project Python. Restore the project's environment before rebuilding. 1>&2
    exit /b 1
)
".venv\Scripts\python.exe" -B scripts\rebuild_final_delivery.py %*
exit /b %errorlevel%
