@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
call _PY.cmd followup\read.py
if errorlevel 1 call _PY.cmd lab.py show
if errorlevel 1 pause
