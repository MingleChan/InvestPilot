@echo off
setlocal
pushd "%~dp0" || exit /b 1
if exist ".venv\Scripts\python.exe" goto local
where py >nul 2>nul
if errorlevel 1 goto python
py -3 -B -m investpilot.bootstrap install %*
goto done
:python
where python >nul 2>nul
if errorlevel 1 goto missing
python -B -m investpilot.bootstrap install %*
goto done
:local
".venv\Scripts\python.exe" -B -m investpilot.bootstrap install %*
goto done
:missing
echo Install Python 3.11.5 or later with venv; 3.12 is recommended. 1>&2
popd
exit /b 1
:done
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
