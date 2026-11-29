@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Project dependencies are missing. Run uv sync from this folder.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m scripts.mentor_results %*
if errorlevel 1 pause
