<#
.SYNOPSIS
  Start the Animated Video Generator. -Console keeps a console open with the app's own messages.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File start.ps1
  powershell -ExecutionPolicy Bypass -File start.ps1 -Console C:\videos\my-project
#>
param([switch]$Console, [string]$Project = "")
Set-Location $PSScriptRoot
$exe = if ($Console) { ".venv-app\Scripts\python.exe" } else { ".venv-app\Scripts\pythonw.exe" }
if (-not (Test-Path $exe)) {
    Write-Host "The app is not set up yet. Run: powershell -ExecutionPolicy Bypass -File setup.ps1" -ForegroundColor Yellow
    exit 1
}
$argv = @("-m", "app")
if ($Project) { $argv += $Project }
if ($Console) { & $exe @argv } else { Start-Process -FilePath $exe -ArgumentList $argv -WorkingDirectory $PSScriptRoot }
