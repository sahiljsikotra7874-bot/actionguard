@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m actionguard windows
if errorlevel 1 pause
