@echo off
cd /d "%~dp0"
title Jarvis voice setup
".venv\Scripts\python.exe" setup.py voice
echo.
echo Close Jarvis and open him again to use the new voice.
pause
