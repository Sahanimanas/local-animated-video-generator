<#
.SYNOPSIS
  Put a "Video Studio" shortcut on the desktop (and, with -StartMenu, in the Start menu).
  It starts the app window with the app's own Python, no console.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\install-shortcut.ps1
  powershell -ExecutionPolicy Bypass -File scripts\install-shortcut.ps1 -StartMenu
#>
param([switch]$StartMenu)
$root = Split-Path -Parent $PSScriptRoot
$pyw = Join-Path $root ".venv-app\Scripts\pythonw.exe"
if (-not (Test-Path $pyw)) { Write-Host "Run setup.ps1 first: $pyw is missing." -ForegroundColor Yellow; exit 1 }
$icon = Join-Path $root "studio\assets\icon.ico"
$places = @([Environment]::GetFolderPath("Desktop"))
if ($StartMenu) { $places += [Environment]::GetFolderPath("Programs") }
$shell = New-Object -ComObject WScript.Shell
foreach ($dir in $places) {
    $lnk = $shell.CreateShortcut((Join-Path $dir "Video Studio.lnk"))
    $lnk.TargetPath = $pyw
    $lnk.Arguments = "-m studio"
    $lnk.WorkingDirectory = $root
    $lnk.IconLocation = "$icon,0"
    $lnk.Description = "Video Studio: plain script to narrated, animated video"
    $lnk.Save()
    Write-Host "Shortcut: $(Join-Path $dir 'Video Studio.lnk')"
}
