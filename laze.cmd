@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\ready (
  echo First run: installing Python packages...
  python -m venv .venv && .venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements.txt && type nul > .venv\ready || exit /b 1
)
if not exist web\node_modules (
  echo First run: installing page packages...
  call npm --prefix web ci || exit /b 1
)
call npm --prefix web run build --silent || exit /b 1
.venv\Scripts\python -m agent.main %*
