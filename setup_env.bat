@echo off
setlocal
title eProcure App - Setup

set "APP_ROOT=%~dp0"
if "%APP_ROOT:~-1%"=="\" set "APP_ROOT=%APP_ROOT:~0,-1%"

echo.
echo eProcure App Setup
echo ==================
echo Repo root: %APP_ROOT%
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not available in PATH.
    echo Install Python 3.11+ and run this script again.
    exit /b 1
)

where node >nul 2>&1
if errorlevel 1 (
    echo ERROR: Node.js is not available in PATH.
    echo Install Node.js LTS and run this script again.
    exit /b 1
)

echo [1/4] Creating backend virtual environment if needed...
if not exist "%APP_ROOT%\backend\venv\Scripts\python.exe" (
    python -m venv "%APP_ROOT%\backend\venv"
    if errorlevel 1 exit /b 1
)

echo [2/4] Installing backend dependencies...
call "%APP_ROOT%\backend\venv\Scripts\activate.bat"
python -m pip install --upgrade pip
python -m pip install -r "%APP_ROOT%\backend\requirements.txt"
if errorlevel 1 exit /b 1

echo [3/4] Installing frontend dependencies...
cd /d "%APP_ROOT%\frontend"
call npm install
if errorlevel 1 exit /b 1

echo [4/4] Preparing local environment file...
if not exist "%APP_ROOT%\backend\.env" (
    copy "%APP_ROOT%\backend\.env.example" "%APP_ROOT%\backend\.env" >nul
    echo Created backend\.env from backend\.env.example
    echo Update backend\.env with real SMTP credentials before sending mail.
) else (
    echo backend\.env already exists.
)

echo.
echo Setup complete.
echo Next steps:
echo 1. Review backend\.env
echo 2. Run start_all.bat
echo.
