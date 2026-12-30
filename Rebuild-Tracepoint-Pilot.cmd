@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Project dependencies are missing. Run uv sync from this folder.
    exit /b 1
)
if "%~1"=="" (
    echo Usage: Rebuild-Tracepoint-Pilot.cmd NEW_OUTPUT_ZIP
    exit /b 2
)
if exist "%~1" (
    echo Refusing to overwrite an existing ZIP. Select a new path.
    exit /b 2
)
".venv\Scripts\python.exe" -m scripts.build_offline_tracepoint --deps ".build\tracepoint-offline-wheels-v1" --out "%~1"
exit /b %errorlevel%
