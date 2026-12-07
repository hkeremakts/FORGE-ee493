<#
.SYNOPSIS
Copies the live map and your arena file to the Raspberry Pi, runs the map there and prints its address.
Ctrl+C stops it. See livemap/README.md.
.EXAMPLE
.\live_map.ps1
.EXAMPLE
.\live_map.ps1 -Range calibrated
.EXAMPLE
.\live_map.ps1 -Stop      # only if a map was left running after a lost connection
#>
param(
    [string]$Config = 'config/arena_live.yaml',
    [ValidateSet('raw','calibrated')][string]$Range,
    [ValidateRange(1024,65535)][int]$Port = 8080,
    [string]$PiAddress = '100.67.246.121',
    [string]$Key = "$HOME\.ssh\raptor_logger",
    [switch]$Stop
)
$ErrorActionPreference = 'Stop'
$target = "raptor@$PiAddress"
$options = @('-i', $Key, '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
             '-o', 'ServerAliveInterval=5', '-o', 'ServerAliveCountMax=3')

function Stop-Map {
    # Single quotes for the Pi's shell: Windows PowerShell removes double quotes from arguments.
    # [u] keeps the pattern from matching the shell that runs this very command.
    ssh @options $target "pkill -TERM -f '[u]wb_cli.py map live' && sleep 2; ! pgrep -f '[u]wb_cli.py map live'"
    if ($LASTEXITCODE -eq 0) { Write-Host 'No map is running on the Pi.' }
    elseif ($LASTEXITCODE -eq 255) { Write-Warning 'Cannot reach the Pi. Run .\live_map.ps1 -Stop once it is back.' }
    else { Write-Warning 'The map is still running on the Pi.' }
}

if ($Stop) { Stop-Map; return }

Push-Location $PSScriptRoot
$archive = Join-Path ([IO.Path]::GetTempPath()) 'uwb_live_map.tar'
$running = $false
try {
    $name = Split-Path -Leaf $Config
    if (-not (Test-Path "config/$name")) { throw "There is no config/$name in $PSScriptRoot" }
    python uwb_cli.py map check --config "config/$name"
    if ($LASTEXITCODE -ne 0) { throw "Fix config/$name first." }

    # Only the code, the calibration models and this arena file. Other files on the Pi stay as they are.
    & "$env:SystemRoot\System32\tar.exe" -cf $archive --exclude __pycache__ communication localization ranging livemap `
        uwb_cli.py config/calibration/ACTIVE_PROFILE config/calibration/models config/calibration/profiles "config/$name"
    if ($LASTEXITCODE -ne 0) { throw 'Could not pack the files.' }
    Write-Host "Copying to the Pi ($PiAddress)..."
    scp -q @options $archive "${target}:uwb_live_map.tar"
    if ($LASTEXITCODE -ne 0) { throw "Cannot reach the Pi at $PiAddress. Is it on, and is Tailscale connected on both?" }

    $command = "mkdir -p raptor/uwb_cal && cd raptor/uwb_cal && tar xmf ~/uwb_live_map.tar && rm ~/uwb_live_map.tar && " +
        "exec python3 uwb_cli.py map live --host $PiAddress --port $Port --config config/$name"
    if ($Range) { $command += " --range $Range" }
    $running = $true
    ssh -t @options $target $command
    # 255 means the connection broke, so the map may still be running. Anything else means it has ended.
    if ($LASTEXITCODE -ne 255) { $running = $false }
} finally {
    if ($running) { Stop-Map }
    Remove-Item $archive -ErrorAction SilentlyContinue
    Pop-Location
}
