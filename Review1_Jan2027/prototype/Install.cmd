@echo off
rem Sets up TRAIL on a new Windows computer. Needs Python 3.10 or newer and, this one time, the internet.
cd /d "%~dp0"
where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
if not exist .venv\Scripts\python.exe (echo Python was not found. Install Python 3.10 or newer from python.org and try again. & pause & exit /b 1)
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt || (echo The installation did not finish. & pause & exit /b 1)
echo TRAIL is installed. Start it with Start-Prototype.cmd.
pause
