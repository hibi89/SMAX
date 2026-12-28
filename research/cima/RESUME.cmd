@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
call _PY.cmd lab.py resume
if errorlevel 1 pause
