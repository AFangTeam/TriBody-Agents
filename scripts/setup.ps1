$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = if ($env:TRIBODY_PYTHON) { $env:TRIBODY_PYTHON } else { "python" }

Push-Location $Root
try {
    & $Py -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Python 3.10+ is required."
        exit 1
    }
    & $Py -m tribody init
    Write-Host "TriBody workspace initialized."
    Write-Host "Run 'powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1 -Demo' to preview."
} finally {
    Pop-Location
}
