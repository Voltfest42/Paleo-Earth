@echo off
setlocal
cd /d "%~dp0" || exit /b 1
py -3.14 -u recent_sources.py --bed-only
pause
