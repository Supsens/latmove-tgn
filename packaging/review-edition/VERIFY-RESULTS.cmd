@echo off
setlocal
cd /d "%~dp0" || exit /b 1
"Workstation\engine\python.exe" -I -B "Tracepoint-Score-Audit.zip"
set "AUDIT_EXIT=%errorlevel%"
if "%~1"=="" pause
exit /b %AUDIT_EXIT%
