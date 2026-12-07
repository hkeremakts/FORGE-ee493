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

# Values saved on the map page are on the Pi. Bring them into the PC file, which is the one that gets copied.
function Sync-Arena([string]$name) {
    $file = "raptor/uwb_cal/config/$name"
    $base = ssh @options $target "test ! -f $file.page || cat $file.page"
    if ($LASTEXITCODE -ne 0) { throw "Cannot reach the Pi at $PiAddress. Is it on, and is Tailscale connected on both?" }
    if (-not $base) { return }
    $fetched = Join-Path ([IO.Path]::GetTempPath()) 'uwb_arena_from_pi.yaml'
    scp -q @options "${target}:$file" $fetched
    if ($LASTEXITCODE -ne 0) { throw "Could not fetch the arena file saved on the page." }
    $mine = Join-Path $PSScriptRoot "config/$name"
    if ((Get-FileHash $mine -Algorithm SHA256).Hash -eq "$base".Trim()) {
        Copy-Item $fetched $mine -Force
        Write-Host "config/$name now holds the values saved on the map page."
    } else {
        Copy-Item $fetched "$mine.from_pi" -Force
        Write-Warning "config/$name was changed on the PC and on the page. The PC file is used; the page's version is config/$name.from_pi"
    }
    Remove-Item $fetched
    ssh @options $target "rm -f $file.page"
}

if ($Stop) { Stop-Map; Sync-Arena (Split-Path -Leaf $Config); return }

Push-Location $PSScriptRoot
$archive = Join-Path ([IO.Path]::GetTempPath()) 'uwb_live_map.tar'
$running = $false
$started = $false
try {
    $name = Split-Path -Leaf $Config
    if (-not (Test-Path "config/$name")) { throw "There is no config/$name in $PSScriptRoot" }
    Sync-Arena $name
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
    $started = $true
    ssh -t @options $target $command
    # 255 means the connection broke, so the map may still be running. Anything else means it has ended.
    if ($LASTEXITCODE -ne 255) { $running = $false }
} finally {
    if ($running) { Stop-Map }
    if ($started) {
        try { Sync-Arena $name } catch { Write-Warning "$_ Values saved on the page are fetched at the next start." }
    }
    Remove-Item $archive -ErrorAction SilentlyContinue
    Pop-Location
}
