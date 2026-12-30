@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Missing project environment; see research\guide_kev_v1\README.md. 1>&2
  exit /b 1
)
".venv\Scripts\python.exe" -B -m research.guide_kev_v1.run %*
exit /b %errorlevel%
