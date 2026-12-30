@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Missing project Python. Restore the project environment with PyMuPDF before rebuilding. 1>&2
    exit /b 1
)
".venv\Scripts\python.exe" -B scripts\rebuild_research_paper.py %*
exit /b %errorlevel%
