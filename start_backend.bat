@echo off
setlocal

cd /d "%~dp0backend"

if not exist "venv\Scripts\python.exe" (
    echo Virtual environment not found. Run "setup_env.bat" first.
    pause
    exit /b 1
)

call "venv\Scripts\activate.bat"
python main.py
