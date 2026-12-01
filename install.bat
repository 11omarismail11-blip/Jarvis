@echo off
setlocal
cd /d "%~dp0"
title Jarvis setup

where py >nul 2>nul
if errorlevel 1 (
  echo Python isn't installed yet. Installing Python 3.12 for you...
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  echo.
  echo If Python installed, close this window and double-click install.bat again.
  echo If it didn't, get Python 3.12 from python.org, tick "Add python.exe to PATH",
  echo then run install.bat again.
  pause
  exit /b 1
)

set "PY=py -3"
py -3.12 -c "" >nul 2>nul && set "PY=py -3.12"
py -3.11 -c "" >nul 2>nul && set "PY=py -3.11"

echo Creating a private Python environment...
%PY% -m venv .venv || (echo Couldn't create the environment. & pause & exit /b 1)

echo Installing Jarvis's parts (this takes a few minutes)...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo Install failed - see the error above. & pause & exit /b 1)

echo Downloading the "Hey Jarvis" wake word model...
".venv\Scripts\python.exe" -c "import openwakeword.utils as u; u.download_models(model_names=['hey_jarvis'])"

".venv\Scripts\python.exe" setup.py all

echo.
".venv\Scripts\python.exe" make_shortcut.py

echo.
echo All set. Open Jarvis from the icon on your desktop.
pause
