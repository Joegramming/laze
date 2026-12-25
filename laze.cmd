@echo off
rem Double-click to start. From Git Bash: ./laze.cmd
setlocal
title Laze
cd /d "%~dp0"
rem Windows shows a zip as a folder. Opened in there, this file runs without the others.
if not exist requirements.txt (
  echo Extract the whole zip first, then open laze.cmd from the extracted folder.
  goto failed
)
if not exist .venv\Scripts\python.exe (
  python -m venv .venv || goto failed
)
fc /b requirements.txt .venv\ready >nul 2>&1
if errorlevel 1 (
  echo Installing Python packages...
  .venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements.txt || goto failed
  copy /y requirements.txt .venv\ready >nul
)
rem Release zips have the page built already. Vite deletes this file when it builds.
fc /b agent\__init__.py web\dist\prebuilt >nul 2>&1
if not errorlevel 1 goto start
fc /b web\package-lock.json web\node_modules\ready >nul 2>&1
if errorlevel 1 (
  echo Installing page packages...
  call npm --prefix web ci || goto failed
  copy /y web\package-lock.json web\node_modules\ready >nul
)
call npm --prefix web run build --silent || goto failed
:start
.venv\Scripts\python -m agent.start %* || goto failed
exit /b 0

:failed
echo.
echo Laze stopped because of the problem above.
pause
exit /b 1
