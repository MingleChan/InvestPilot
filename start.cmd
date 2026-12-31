@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m investpilot serve %*
  exit /b
)
where py >nul 2>nul
if errorlevel 1 (python -m investpilot serve %*) else (py -3 -m investpilot serve %*)
