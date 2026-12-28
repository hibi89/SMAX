@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
call _PY.cmd test_lab.py
pause
