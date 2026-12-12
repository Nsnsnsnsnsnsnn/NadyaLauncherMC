@echo off
setlocal
cd /d "%~dp0"

echo === NadyaLauncher build ===
where python >nul 2>nul
if errorlevel 1 (
  echo Python not found in PATH. Install Python 3.10+ and try again.
  pause
  exit /b 1
)

python build.py
set EXIT_CODE=%ERRORLEVEL%

if not "%EXIT_CODE%"=="0" (
  echo.
  echo Build failed. Exit code: %EXIT_CODE%
  pause
  exit /b %EXIT_CODE%
)

echo.
echo Build completed successfully.
echo EXE: %~dp0dist\NadyaLauncher.exe
echo Desktop shortcut was created.
pause
endlocal