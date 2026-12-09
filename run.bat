@echo off
rem Start Video Studio (no console window). Run setup.ps1 once first.
rem   run.bat --browser   opens the same UI in your browser instead of a window
setlocal
cd /d "%~dp0"
if not exist ".venv-app\Scripts\pythonw.exe" (
  echo The app is not set up yet. Run:  powershell -ExecutionPolicy Bypass -File setup.ps1
  pause
  exit /b 1
)
if /i "%~1"=="--browser" (
  ".venv-app\Scripts\python.exe" -m studio --browser
) else (
  start "" ".venv-app\Scripts\pythonw.exe" -m studio %*
)
