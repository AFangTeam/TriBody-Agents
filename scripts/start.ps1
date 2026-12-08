param(
    [switch]$Demo,
    [switch]$Lan,
    [switch]$ReadOnlyLan,
    [string]$HostAddr = "",
    [int]$Port = 0
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = if ($env:TRIBODY_PYTHON) { $env:TRIBODY_PYTHON } else { "python" }

$ArgsList = @("-m", "tribody", "serve")
if ($Demo) { $ArgsList += "--demo" }
if ($Lan) { $ArgsList += "--lan" }
if ($ReadOnlyLan) { $ArgsList += "--read-only-lan" }
if ($HostAddr) { $ArgsList += @("--host", $HostAddr) }
if ($Port -gt 0) { $ArgsList += @("--port", "$Port") }

Push-Location $Root
try {
    & $Py @ArgsList
} finally {
    Pop-Location
}
