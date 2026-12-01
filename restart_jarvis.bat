@echo off
cd /d "%~dp0"
title Restarting Jarvis
echo Restarting Jarvis...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { ($_.Name -like 'python*' -and $_.CommandLine -like '*app.py*' -and $_.CommandLine -like '*jarvis*') -or $_.CommandLine -like '*jarvis\.window*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
timeout /t 2 /nobreak >nul
start "" ".venv\Scripts\pythonw.exe" app.py
