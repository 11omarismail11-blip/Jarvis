@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run install.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" make_shortcut.py --startup
echo To undo, delete Jarvis from: %APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup
pause
