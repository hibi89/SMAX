@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
py -3.11 -I -B -X utf8 -c "import sys" >nul 2>&1
if not errorlevel 1 (
  py -3.11 -I -B -X utf8 %*
  if errorlevel 1 exit /b 1
  exit /b 0
)
python -I -B -X utf8 -c "import sys;sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 (
  python -I -B -X utf8 %*
  if errorlevel 1 exit /b 1
  exit /b 0
)
echo Python 3.11 or newer is required. See README.md.
exit /b 1
