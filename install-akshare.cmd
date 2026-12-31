@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m investpilot install akshare
  exit /b
)
where py >nul 2>nul
if errorlevel 1 (python -m investpilot install akshare) else (py -3 -m investpilot install akshare)
