@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
title SMAX CIMA - leave this window open
call _PY.cmd lab.py resume || goto failed
call _PY.cmd lab.py watch --open
if not errorlevel 1 exit /b 0
:failed
echo Check for another running lab or see README.md.
pause
exit /b 1
