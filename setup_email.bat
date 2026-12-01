@echo off
cd /d "%~dp0"
title Jarvis email setup
if not exist ".venv\Scripts\python.exe" (
  echo Run install.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" setup.py email
echo.
echo Close and reopen Jarvis for this to take effect.
pause
