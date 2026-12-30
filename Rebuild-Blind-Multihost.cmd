@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Project Python environment missing. See START-HERE.md. 1>&2
  exit /b 1
)
".venv\Scripts\python.exe" -B -m scripts.blind_pico_adapter --download || exit /b 1
".venv\Scripts\python.exe" -B -m scripts.blind_multihost picodomain picodomain_transport authchain_v2_control %* || exit /b 1
echo Wrote comparison.csv and hop_ranks.csv in each dataset folder.
exit /b 0
