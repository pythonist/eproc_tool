@echo off
setlocal
title eProcure App - Start

set "APP_ROOT=%~dp0"

if not exist "%APP_ROOT%backend\venv\Scripts\python.exe" (
    echo Backend virtual environment not found. Run "setup_env.bat" first.
    pause
    exit /b 1
)

if not exist "%APP_ROOT%frontend\node_modules" (
    echo Frontend dependencies not found. Run "setup_env.bat" first.
    pause
    exit /b 1
)

start "eProcure Backend" cmd /k "cd /d %APP_ROOT%backend && call venv\Scripts\activate.bat && python main.py"
timeout /t 4 /nobreak >nul
start "eProcure Frontend" cmd /k "cd /d %APP_ROOT%frontend && npm run dev"
timeout /t 6 /nobreak >nul
start http://127.0.0.1:5173
