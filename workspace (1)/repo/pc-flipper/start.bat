@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (echo Install Python 3.11+ from python.org and enable "Add to PATH". & pause & exit /b 1)
py -3 -c "import sys; assert sys.version_info >= (3,11)" 2>nul
if errorlevel 1 (echo Python 3.11+ required. & pause & exit /b 1)
if not exist .venv\Scripts\python.exe py -3 -m venv .venv
if errorlevel 1 goto fail
set PY=.venv\Scripts\python.exe
%PY% -m pip install -r backend\requirements.txt
if errorlevel 1 goto fail
where npm >nul 2>nul
if errorlevel 1 (echo Install Node.js 20+ from nodejs.org. & pause & exit /b 1)
pushd frontend
call npm ci
if errorlevel 1 goto fail
call npm run build
if errorlevel 1 goto fail
popd
set PYTHONPATH=%CD%\backend
if not defined PORT set PORT=8000
echo Open http://localhost:%PORT% and enter the access code printed below.
%PY% backend\app\run.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Installation or startup failed. Read the error above.
pause
exit /b 1
