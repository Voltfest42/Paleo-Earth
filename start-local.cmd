@echo off
setlocal
cd /d "%~dp0" || exit /b 1
py -3 -V >nul 2>&1
if errorlevel 1 (
    python -u scripts\serve_local.py --open
) else (
    py -3 -u scripts\serve_local.py --open
)
if errorlevel 1 (
    echo Could not start Paleo Earth. Check the message above and your Python 3 installation.
    pause
    exit /b 1
)
