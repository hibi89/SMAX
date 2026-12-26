@echo off
cd /d "%~dp0"
python -B local.py
if errorlevel 1 pause
