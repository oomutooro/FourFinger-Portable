@echo off
cd /d "%~dp0"
if not exist ".git" (
  echo This is a ZIP copy. Download a fresh ZIP into a new folder or use git clone.
  goto finish
)
git diff --quiet HEAD --
if errorlevel 1 (
  echo Local edits or trading data detected. Update a separate read-only clone instead.
  goto finish
)
git pull --ff-only origin main
if errorlevel 1 goto finish
runtime\python.exe -B checkpoint.py
if errorlevel 1 goto finish
call Dashboard.cmd
:finish
pause
