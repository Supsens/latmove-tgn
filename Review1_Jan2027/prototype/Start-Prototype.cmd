@echo off
title TRAIL Console
cd /d "%~dp0"
set PY=%USERPROFILE%\mp-env\Scripts\python.exe
if not exist "%PY%" set PY=%~dp0.venv\Scripts\python.exe
if not exist "%PY%" set PY=%~dp0..\..\.venv\Scripts\python.exe
if not exist "%PY%" (echo TRAIL is not installed yet. Run Install.cmd first. & pause & exit /b 1)
echo Starting TRAIL. The window opens in a few seconds. Close this black window to stop TRAIL.
netstat -ano | findstr /r /c:"127.0.0.1:8070 .*LISTENING" >nul
if not errorlevel 1 (echo TRAIL is already running. Close its other black window, then start it again. & pause & exit /b 1)
rem Wait until the server answers, then open TRAIL in its own window.
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 90;$i++){try{Invoke-WebRequest http://127.0.0.1:8070/ -UseBasicParsing -TimeoutSec 2|Out-Null;break}catch{Start-Sleep 1}}; try{Start-Process msedge '--app=http://127.0.0.1:8070/ --start-maximized' -ErrorAction Stop}catch{Start-Process http://127.0.0.1:8070/}"
"%PY%" -X utf8 server.py %*
pause
