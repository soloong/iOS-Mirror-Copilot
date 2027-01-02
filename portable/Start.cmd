@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
if exist python\python.exe (
  python\python.exe -E -s -B desktop.py
  if errorlevel 1 pause
  exit /b
)
where py >nul 2>&1
if errorlevel 1 (
  python -B desktop.py
) else (
  py -3 -B desktop.py
)
if errorlevel 1 pause
