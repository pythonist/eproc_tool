@echo off
setlocal

cd /d "%~dp0frontend"

if not exist "node_modules" (
    echo Frontend dependencies not found. Run "setup_env.bat" first.
    pause
    exit /b 1
)

npm run dev
