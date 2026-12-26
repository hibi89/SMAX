@echo off
python -B -X utf8 "%~dp0issue.py"
if errorlevel 1 pause
