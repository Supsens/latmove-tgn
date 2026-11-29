@echo off
setlocal
if not exist "%~dp0..\..\Rebuild-Phase3.cmd" (
  echo This launcher requires the research checkout. See README.md. 1>&2
  exit /b 1
)
call "%~dp0..\..\Rebuild-Phase3.cmd" %*
exit /b %errorlevel%
