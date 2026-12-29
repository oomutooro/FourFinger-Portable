@echo off
cd /d "%~dp0"
runtime\python.exe -B manage.py Check
if errorlevel 1 echo Command failed. Check the message above.
pause
