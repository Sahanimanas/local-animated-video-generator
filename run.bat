@echo off
rem Start the Animated Video Generator (no console window). Run setup.ps1 once first.
setlocal
cd /d "%~dp0"
if not exist ".venv-app\Scripts\pythonw.exe" (
  echo The app is not set up yet. Run:  powershell -ExecutionPolicy Bypass -File setup.ps1
  pause
  exit /b 1
)
start "" ".venv-app\Scripts\pythonw.exe" -m app %*
