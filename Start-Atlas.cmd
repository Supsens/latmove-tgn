@echo off
setlocal
cd /d "%~dp0"
if exist "delivery\atlas\Tracepoint-Atlas.html" (
    start "" "%~dp0delivery\atlas\Tracepoint-Atlas.html"
    exit /b 0
)
echo Build the offline file with scripts\build_atlas.py first.
exit /b 1
