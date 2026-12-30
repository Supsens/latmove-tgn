@echo off
setlocal
cd /d "%~dp0" || exit /b 1
call Rebuild-Phase3.cmd --ensure || exit /b 1
if /i "%~1"=="--results-only" exit /b 0
call Start-Tracepoint.cmd %*
exit /b %errorlevel%
