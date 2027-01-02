@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist "python\pythonw.exe" goto console
start "" "python\pythonw.exe" -E -s -B launch.pyw
exit /b %errorlevel%
:console
call Start.cmd
