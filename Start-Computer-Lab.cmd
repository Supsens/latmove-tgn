@echo off
rem Compatibility shortcut for the operations console. Research reports run separately.
call "%~dp0Start-Tracepoint.cmd" %*
exit /b %errorlevel%
