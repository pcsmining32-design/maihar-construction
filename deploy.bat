@echo off
title Maihar Construction - One Click Deploy
cd /d "%~dp0"

echo ============================================
echo  Maihar Construction - Deploy
echo ============================================
echo.

where node >nul 2>nul
if errorlevel 1 (
  echo Node.js is not installed. Install it from https://nodejs.org and run this file again.
  pause
  exit /b 1
)

echo [1/3] Running tests...
call npm test
if errorlevel 1 (
  echo.
  echo TESTS FAILED. Deploy cancelled. The live site was NOT changed.
  pause
  exit /b 1
)

echo.
echo [2/3] Deploying to Cloudflare (first time: a browser window opens, click Allow)...
call npx wrangler deploy
if errorlevel 1 (
  echo.
  echo DEPLOY FAILED. Read the message above. The previous live version is still running.
  pause
  exit /b 1
)

echo.
echo [3/3] Done. Live site:
echo https://maihar-construction.pcsmining32.workers.dev/shell/index.html
echo.
pause
