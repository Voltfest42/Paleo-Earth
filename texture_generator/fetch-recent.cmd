@echo off
setlocal
cd /d "%~dp0" || exit /b 1
py -3.14 -u recent_sources.py
if errorlevel 1 echo Some downloads could not be completed. See sources\recent\download-status.txt.
pause
