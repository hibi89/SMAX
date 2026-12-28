@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
echo This adds SMAX-CIMA-User-v1.cmd to your Windows Startup folder.
echo It starts this research lab at sign-in. DISABLE_LOGIN.cmd reverses it.
choice /C YN /N /M "Enable automatic start and run now? [Y/N] "
if errorlevel 2 exit /b
if not errorlevel 1 exit /b
call _PY.cmd launch.py enable || goto failed
call START.cmd
exit /b
:failed
pause
