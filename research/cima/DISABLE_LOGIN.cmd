@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
call _PY.cmd launch.py disable
call _PY.cmd lab.py stop
pause
