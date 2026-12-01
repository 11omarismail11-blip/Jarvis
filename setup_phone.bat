@echo off
cd /d "%~dp0"
title Link Jarvis to your iPhone
if not exist ".venv\Scripts\python.exe" (
  echo Run install.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" setup.py phone
echo.
echo Close and reopen Jarvis for this to take effect.
pause
