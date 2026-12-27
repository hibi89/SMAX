@echo off
cd /d "%~dp0"
python -B -X utf8 order_demo.py
if errorlevel 1 pause
