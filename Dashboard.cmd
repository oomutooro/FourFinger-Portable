@echo off
"%~dp0runtime\python.exe" -B "%~dp0trial\risk_snapshot.py"
start "" "%~dp0trial\Dashboard.html"
