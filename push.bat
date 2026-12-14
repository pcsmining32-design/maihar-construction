@echo off
title Maihar Construction - Upload to GitHub
cd /d "%~dp0"

echo ============================================
echo  Upload this whole folder to GitHub
echo ============================================
echo.

where git >nul 2>nul
if errorlevel 1 (
  echo Git is not installed.
  echo Install it from https://git-scm.com/download/win and run this file again.
  pause
  exit /b 1
)

if not exist ".git" (
  echo First time setup: linking this folder to GitHub...
  git init -q -b main
  git remote add origin https://github.com/pcsmining32-design/maihar-construction.git
  git fetch -q origin
  if errorlevel 1 (
    echo Could not reach GitHub. Check internet and sign in, then run again.
    rmdir /s /q .git
    pause
    exit /b 1
  )
  git reset -q origin/main
)

git config user.email >nul 2>nul
if errorlevel 1 git config user.email "pcsmining32@gmail.com"
git config user.name >nul 2>nul
if errorlevel 1 git config user.name "pcsmining32-design"

git add -A
git diff --cached --quiet
if not errorlevel 1 (
  echo Nothing new to upload. GitHub already has everything.
  pause
  exit /b 0
)

echo.
echo These files will be uploaded. A = new, M = changed, D = deleted from GitHub:
echo.
git status --short
echo.
set /p OK=Upload to GitHub now? Type Y and press Enter: 
if /i not "%OK%"=="Y" (
  echo Cancelled. Nothing was uploaded.
  pause
  exit /b 0
)

git commit -q -m "Update from PC %date% %time%"
git push -u origin main
if errorlevel 1 (
  echo.
  echo UPLOAD FAILED. Read the message above. Nothing on GitHub was changed.
  pause
  exit /b 1
)

echo.
echo Done. Open: https://github.com/pcsmining32-design/maihar-construction
echo.
pause
