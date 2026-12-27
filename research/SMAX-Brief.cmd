@echo off
python -I -B -X utf8 "%~dp0brief.py" --open
if errorlevel 1 pause
