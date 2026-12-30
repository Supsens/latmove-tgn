@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Missing project Python. Use uv sync --frozen in this checkout; see delivery\phase3\README.md. 1>&2
  exit /b 1
)
".venv\Scripts\python.exe" -B -m scripts.phase3_handoff %*
exit /b %errorlevel%
