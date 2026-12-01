@echo off
title Upload Jarvis to GitHub
cd /d "%~dp0"
echo.
echo  === Uploading Jarvis to GitHub ===
echo.
where git >nul 2>nul || (echo Installing Git... & winget install -e --id Git.Git --accept-source-agreements --accept-package-agreements)
where gh  >nul 2>nul || (echo Installing GitHub CLI... & winget install -e --id GitHub.cli --accept-source-agreements --accept-package-agreements)
set "PATH=%PATH%;C:\Program Files\Git\cmd;C:\Program Files\GitHub CLI"
gh auth status >nul 2>nul || (echo. & echo A browser will open - sign in to GitHub and click Authorize. & gh auth login --web --git-protocol https)
if not exist ".git" (
  git init -b main
  git add -A
  git -c user.name="Jarvis" -c user.email="jarvis@users.noreply.github.com" commit -m "Jarvis voice assistant"
)
gh repo view Jarvis >nul 2>nul && (
  for /f %%u in ('gh api user --jq .login') do git remote add origin https://github.com/%%u/Jarvis.git 2>nul
  git push -u origin main
) || gh repo create Jarvis --private --source . --push
echo.
echo  Done! Opening your repo...
gh repo view Jarvis --web
pause
