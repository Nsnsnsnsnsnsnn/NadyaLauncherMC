@echo off
cd /d "%~dp0"

echo Creating desktop shortcut...
if not exist "%userprofile%\Desktop" (
    md "%userprofile%\Desktop"
)

set "ICO_PATH=%userprofile%\Desktop\NadyaLauncher.ico"
if not exist "%ICO_PATH%" (
    set "ICO_PATH=C:\Users\Мой юзер\Desktop\NadyaLauncher.ico"
)

if not exist "%ICO_PATH%" (
    echo Icon not found, using exe icon.
    set "ICO_PATH="
)

rem Create the shortcut using Python inline
python -<<'PYEOF'
import os
import sys
from pathlib import Path
try:
    import win32com.client
    shell = win32com.client.Dispatch('WScript.Shell')
    shortcut_path = Path(os.environ.get('USERPROFILE', Path.home())) / 'Desktop' / 'NadyaLauncher.lnk'
    shortcut = shell.CreateShortCut(str(shortcut_path))
    exe = Path(r'C:\Users\Максим\Documents\NadyaLauncher\dist\NadyaLauncher.exe').resolve()
    shortcut.TargetPath = str(exe)
    shortcut.WorkingDirectory = str(exe.parent)
    shortcut.Description = 'NadyaLauncher - Minecraft Launcher'
    if %ICO_PATH%:
        icon_path = Path(%ICO_PATH%).resolve()
        shortcut.IconLocation = str(icon_path)
    else:
        shortcut.IconLocation = str(exe)
    shortcut.save()
    print('Shortcut created:', shortcut_path)
except Exception as e:
    print('Error creating shortcut:', e)
PYEOF

echo Done.
pause >nul