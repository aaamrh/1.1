@echo off
cd /d "%~dp0"
git pull --ff-only
python web.py
if errorlevel 1 pause
