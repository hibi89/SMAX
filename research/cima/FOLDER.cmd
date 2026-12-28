@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
if exist "%LOCALAPPDATA%\SMAX-CIMA\lab-v1" start "" explorer.exe "%LOCALAPPDATA%\SMAX-CIMA\lab-v1"
