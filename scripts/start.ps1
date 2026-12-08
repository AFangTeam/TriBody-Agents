param(
    [switch]$Demo,
    [switch]$Lan,
    [switch]$ReadOnlyLan,
    [string]$HostAddr = "",
    [int]$Port = 0
)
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

$ArgsList = @() + $PyPrefix + @("-m", "tribody", "serve")
if ($Demo) { $ArgsList += "--demo" }
if ($Lan) { $ArgsList += "--lan" }
if ($ReadOnlyLan) { $ArgsList += "--read-only-lan" }
if ($HostAddr) { $ArgsList += @("--host", $HostAddr) }
if ($Port -gt 0) { $ArgsList += @("--port", "$Port") }

Push-Location $Root
try {
    & $PyExe @ArgsList
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
