@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" exit /b 1
".venv\Scripts\python.exe" -B -m scripts.multisite_shadow_demo %*
exit /b %errorlevel%
