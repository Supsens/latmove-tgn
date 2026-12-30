@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo Project Python is missing. Install the locked project environment with uv sync --frozen.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -B -m results_final_delivery.external_time_sensitivity %*
set "rebuild_status=%errorlevel%"
if "%~1"=="" pause
exit /b %rebuild_status%
