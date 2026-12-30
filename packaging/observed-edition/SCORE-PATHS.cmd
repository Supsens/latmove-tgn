@echo off
setlocal
"%~dp0engine\python.exe" -B -m scripts.observed_auth_replay %*
exit /b %errorlevel%
