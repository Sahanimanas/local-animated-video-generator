<#
.SYNOPSIS
  Re-copy the video engine (explainer.py, characters.py, look.py, tts_kokoro.py) into engine/.

.DESCRIPTION
  The engine is developed in another repository. This copies its four files unchanged into
  this repo's engine/ folder and records where they came from in engine/SOURCE.txt. The app never
  edits these files: everything app-specific lives in runner/ (a subclass of Explainer and a
  wrapper around tts_kokoro), so a sync is always a plain overwrite.

.PARAMETER Source
  The folder that holds the engine files.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\sync-engine.ps1
  powershell -ExecutionPolicy Bypass -File scripts\sync-engine.ps1 -Source D:\work\video
#>
param(
    [string]$Source = "C:\Users\HP\Desktop\brainwave\skolar-platform\design\ai-tutor\video"
)

$ErrorActionPreference = "Stop"
$files = @("explainer.py", "characters.py", "look.py", "tts_kokoro.py")
$dest = Join-Path (Split-Path -Parent $PSScriptRoot) "engine"

if (-not (Test-Path $Source -PathType Container)) {
    Write-Error "Source folder not found: $Source"
}
$missing = $files | Where-Object { -not (Test-Path (Join-Path $Source $_)) }
if ($missing) {
    Write-Error ("Source folder is missing: " + ($missing -join ", "))
}

New-Item -ItemType Directory -Force $dest | Out-Null
foreach ($f in $files) {
    $from = Join-Path $Source $f
    $to = Join-Path $dest $f
    $changed = -not (Test-Path $to) -or ((Get-FileHash $from).Hash -ne (Get-FileHash $to).Hash)
    Copy-Item $from $to -Force
    if ($changed) { Write-Host "  updated   $f" } else { Write-Host "  unchanged $f" }
}

$commit = ""
try {
    $commit = (git -C $Source log -1 --format="%h %cs %s" -- $files 2>$null)
} catch { }
$stamp = @(
    "Engine files copied by scripts/sync-engine.ps1. Do not edit them here; change the source and re-sync.",
    "source: $Source",
    "synced: $(Get-Date -Format 'yyyy-MM-dd HH:mm')",
    "last source commit touching them: $commit"
)
Set-Content -Path (Join-Path $dest "SOURCE.txt") -Value $stamp -Encoding utf8
Write-Host "Engine synced into $dest"
