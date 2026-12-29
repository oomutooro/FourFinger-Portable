@echo off
cd /d "%~dp0"
runtime\python.exe -B manage.py Install
if errorlevel 1 echo Command failed. Check the message above.
pause
