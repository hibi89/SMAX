@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
title SMAX CIMA - automatic research
call _PY.cmd lab.py watch
if errorlevel 1 pause
