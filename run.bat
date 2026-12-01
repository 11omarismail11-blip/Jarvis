@echo off
rem Opens Jarvis with a console window next to it, so you can see errors. The desktop icon opens the app instead.
cd /d "%~dp0"
title Jarvis (console)
if not exist ".venv\Scripts\python.exe" (
  echo Run install.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" app.py
pause
