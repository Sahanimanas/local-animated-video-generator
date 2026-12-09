<#
.SYNOPSIS
  Start Video Studio. -Console keeps a console open with the app's own messages; -Browser opens the UI in
  your browser instead of the app window.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File start.ps1
  powershell -ExecutionPolicy Bypass -File start.ps1 -Browser
#>
param([switch]$Console, [switch]$Browser)
Set-Location $PSScriptRoot
$exe = if ($Console -or $Browser) { ".venv-app\Scripts\python.exe" } else { ".venv-app\Scripts\pythonw.exe" }
if (-not (Test-Path $exe)) {
    Write-Host "The app is not set up yet. Run: powershell -ExecutionPolicy Bypass -File setup.ps1" -ForegroundColor Yellow
    exit 1
}
$argv = @("-m", "studio")
if ($Browser) { $argv += "--browser" }
if ($Console -or $Browser) { & $exe @argv } else { Start-Process -FilePath $exe -ArgumentList $argv -WorkingDirectory $PSScriptRoot }
