@echo off
cd /d "%~dp0"
python -B build.py || exit /b 1
start "" /b python -c "import time,webbrowser;time.sleep(1);webbrowser.open('http://127.0.0.1:48372/')"
node trial.mjs --serve 48372
