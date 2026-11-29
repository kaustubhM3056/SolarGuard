@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python Launcher not found. Install Python 3.10 or newer and enable Add Python to PATH.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Creating project virtual environment...
  py -3 -m venv .venv
  if errorlevel 1 goto :error
)
echo Installing or checking required packages...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :error
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :error
if not exist ".env" copy ".env.example" ".env" >nul
echo.
echo Starting SolarGuard at http://127.0.0.1:5000
timeout /t 2 /nobreak >nul
start "SolarGuard" http://127.0.0.1:5000
".venv\Scripts\python.exe" run.py
if errorlevel 1 goto :error
exit /b 0
:error
echo.
echo Setup or startup failed. Read the error above and check README.md troubleshooting.
pause
exit /b 1
