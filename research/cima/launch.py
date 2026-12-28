"""Explicit, reversible per-user Startup entry. Only used from an opt-in command."""
import os
from pathlib import Path
import sys


def directory():
    if os.name!='nt':raise RuntimeError('Windows only')
    import ctypes
    space=ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None,7,None,0,space)!=0:raise OSError('Startup unavailable')
    return Path(space.value)


def startup_script(folder):
    # The Startup .cmd contains ASCII only. The absolute location lives in a separate
    # UTF-8 file; avoid interpolating paths into shell commands.
    if not (folder/'WATCH.cmd').is_file():raise FileNotFoundError('WATCH.cmd')
    return (r'''@echo off
rem SMAX-CIMA-USER-LOGIN-V1
setlocal DisableDelayedExpansion
chcp 65001 >nul
set "CIMALOC="
set /p "CIMALOC="<"%LOCALAPPDATA%\SMAX-CIMA\install-location.txt"
if not defined CIMALOC exit /b 1
if not exist "%CIMALOC%\WATCH.cmd" exit /b 1
start "SMAX CIMA" /min /D "%CIMALOC%" "%ComSpec%" /d /c WATCH.cmd
''').replace('\n','\r\n').encode('ascii')


def manage(enable,target,location,folder):
    script=startup_script(folder)
    if target.exists() and target.read_bytes()!=script:raise ValueError('Unrecognized Startup file. Left untouched.')
    if enable:
        location.parent.mkdir(exist_ok=True,parents=True)
        if location.exists() and location.read_text(encoding='utf-8').strip()!=str(folder):
            raise ValueError('Disable the other CIMA installation first.')
        location.write_text(str(folder)+'\n',encoding='utf-8')
        if not target.exists():
            with target.open('xb') as f:f.write(script)
    else:
        target.unlink(missing_ok=True)
        location.unlink(missing_ok=True)


if __name__=='__main__':
    if sys.argv[1:] not in (['enable'],['disable']):raise ValueError('enable or disable')
    dest=directory()/'SMAX-CIMA-User-v1.cmd'
    manage(sys.argv[1]=='enable',dest,Path(os.environ['LOCALAPPDATA'])/'SMAX-CIMA'/'install-location.txt',
           Path(__file__).resolve().parent)
    print('Login startup:',sys.argv[1],dest)
