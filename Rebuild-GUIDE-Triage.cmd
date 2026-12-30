@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Project environment missing. See research\guide_org_v1\README.md. 1>&2
  exit /b 1
)
".venv\Scripts\python.exe" -B -m research.guide_org_v1.launch %*
exit /b %errorlevel%
