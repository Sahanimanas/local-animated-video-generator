<#
.SYNOPSIS
  Set up Video Studio: the app's own light Python (PySide6, also the renderer) and the engine's heavy one
  (Manim, Kokoro, torch on the CPU).

.DESCRIPTION
  .venv-app     PySide6 only: the window, the job queue and the frame renderer.
  .venv-engine  torch (CPU build), manim, kokoro, soundfile: narrates and renders. About 1 GB.

  Already have a Python with manim and kokoro? Point the app at it instead of building .venv-engine:
      .\setup.ps1 -EnginePython C:\path\to\.venv\Scripts\python.exe
  It is recorded in .engine-python (Settings in the app can change it later).

.PARAMETER Python
  The Python used to create the virtual environments (3.10 to 3.13). Default: py -3.11, then py -3, then python.
.PARAMETER EnginePython
  Use this existing interpreter for the engine; .venv-engine is not created.
.PARAMETER EngineOnlyExisting
  Do not create .venv-engine (choose the engine Python later in Settings).
.PARAMETER DownloadModel
  Also download the Kokoro model (~330 MB) and the af_heart voice now, so the first narration works offline.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File setup.ps1
  powershell -ExecutionPolicy Bypass -File setup.ps1 -EnginePython "D:\video\.venv\Scripts\python.exe"
#>
param(
    [string]$Python = "",
    [string]$EnginePython = "",
    [switch]$EngineOnlyExisting,
    [switch]$DownloadModel
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Set-Location $root

function Step($text) { Write-Host ""; Write-Host "==> $text" -ForegroundColor Cyan }
function Fail($text) { Write-Host ""; Write-Host "Setup stopped: $text" -ForegroundColor Red; exit 1 }

function Find-BasePython {
    if ($Python) { return @($Python) }
    foreach ($candidate in @(@("py", "-3.11"), @("py", "-3.12"), @("py", "-3"), @("python"))) {
        try {
            $exe = $candidate[0]
            $argv = @($candidate | Select-Object -Skip 1) + @("-c", "import sys; print(sys.version_info[:2] >= (3, 10) and sys.version_info[:2] < (3, 14))")
            $ok = & $exe @argv 2>$null
            if ($LASTEXITCODE -eq 0 -and "$ok".Trim() -eq "True") { return $candidate }
        } catch { }
    }
    return $null
}

function Invoke-Base([string[]]$base, [string[]]$more) {
    $exe = $base[0]
    $argv = @($base | Select-Object -Skip 1) + $more
    & $exe @argv
    if ($LASTEXITCODE -ne 0) { Fail "'$exe $($argv -join ' ')' failed" }
}

$base = Find-BasePython
if (-not $base) { Fail "no Python 3.10 to 3.13 found. Install Python 3.11 from python.org (tick 'Add to PATH'), or pass -Python C:\path\to\python.exe" }
Write-Host "Using Python: $($base -join ' ')"

# ------------------------------------------------------------------ the app
Step "Creating .venv-app (PySide6)"
if (-not (Test-Path ".venv-app\Scripts\python.exe")) { Invoke-Base $base @("-m", "venv", ".venv-app") }
& .venv-app\Scripts\python.exe -m pip install --disable-pip-version-check -q --upgrade pip
& .venv-app\Scripts\python.exe -m pip install --disable-pip-version-check -q -r requirements-app.txt
if ($LASTEXITCODE -ne 0) { Fail "installing PySide6 failed" }

# ------------------------------------------------------------------ the engine
if ($EnginePython) {
    Step "Using the existing engine Python"
    if (-not (Test-Path $EnginePython)) { Fail "$EnginePython does not exist" }
    $check = & $EnginePython -c "import importlib.util as u; print(','.join(m for m in ('manim','kokoro','torch','soundfile') if u.find_spec(m) is None))"
    if ("$check".Trim()) { Write-Host "Warning: $EnginePython has no: $check (the Doctor page will say how to fix it)" -ForegroundColor Yellow }
    Set-Content -Path ".engine-python" -Value (Resolve-Path $EnginePython).Path -Encoding utf8
    Write-Host "Recorded in .engine-python"
} elseif ($EngineOnlyExisting) {
    Step "Skipping .venv-engine: choose the engine Python in the app's Settings"
} else {
    Step "Creating .venv-engine (torch CPU, manim, kokoro): about 1 GB, a few minutes"
    if (-not (Test-Path ".venv-engine\Scripts\python.exe")) { Invoke-Base $base @("-m", "venv", ".venv-engine") }
    $py = ".venv-engine\Scripts\python.exe"
    & $py -m pip install --disable-pip-version-check -q --upgrade pip
    & $py -m pip install --disable-pip-version-check torch --index-url https://download.pytorch.org/whl/cpu
    if ($LASTEXITCODE -ne 0) { Fail "installing torch (CPU) failed" }
    & $py -m pip install --disable-pip-version-check -r requirements-engine.txt
    if ($LASTEXITCODE -ne 0) { Fail "installing manim and kokoro failed" }
    # Kokoro's English pronunciation (misaki) uses this spaCy model; it would otherwise install itself on first use
    & $py -m spacy download en_core_web_sm 2>$null | Out-Null
    if (Test-Path ".engine-python") { Remove-Item ".engine-python" }
    $EnginePython = (Resolve-Path $py).Path
}

if ($DownloadModel -and $EnginePython) {
    Step "Downloading the Kokoro model and the af_heart voice"
    & $EnginePython -c "from kokoro import KPipeline; p = KPipeline(lang_code='a', repo_id='hexgrad/Kokoro-82M'); [r for r in p('Ready.', voice='af_heart')]; print('Kokoro is ready')"
}

Step "Done"
Write-Host "Start Video Studio with run.bat (or: powershell -File start.ps1). Local voices also need the speech engine (Settings in the app)."
