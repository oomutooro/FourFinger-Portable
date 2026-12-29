@echo off
cd /d "%~dp0"
echo Publishes the latest paper ledgers and daily reports to PUBLIC GitHub.
choice /M "Publish this data now"
if not "%errorlevel%"=="1" exit /b
runtime\python.exe -B checkpoint.py --publish
pause
