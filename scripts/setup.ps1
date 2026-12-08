$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$Root = Split-Path -Parent $PSScriptRoot

function Resolve-Python {
    if ($env:TRIBODY_PYTHON) { return , @($env:TRIBODY_PYTHON) }
    if (Get-Command python -ErrorAction SilentlyContinue) { return , @("python") }
    if (Get-Command py -ErrorAction SilentlyContinue) { return , @("py", "-3") }
    throw "Python 3.10+ is required. Install Python or set TRIBODY_PYTHON."
}

$PyCmd = @(Resolve-Python)
$PyExe = [string]$PyCmd[0]
$PyPrefix = if ($PyCmd.Count -gt 1) { @($PyCmd[1..($PyCmd.Count - 1)]) } else { @() }

Push-Location $Root
try {
    & $PyExe @PyPrefix -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Python 3.10+ is required."
        exit 1
    }
    & $PyExe @PyPrefix -m tribody init
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host "TriBody Agent Cockpit workspace initialized."
    Write-Host "Run 'powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1 -Demo' to preview."
} finally {
    Pop-Location
}
