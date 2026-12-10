<#
.SYNOPSIS
Copies the fusion code, with the UWB and IMU code it uses, to the Raspberry Pi, runs the fusion map there and
prints its address. Ctrl+C stops it; then the new recorded sessions are copied to fusion/data/sessions.
Run it from Windows PowerShell on the PC. See YARIN_TEST_PLANI.md.
.EXAMPLE
.\fusion_live.ps1
.EXAMPLE
.\fusion_live.ps1 -Set 'mount.tag_offset_m=[0.12,0.0]'
.EXAMPLE
.\fusion_live.ps1 -Fetch     # only copy new sessions from the Pi to this PC
.EXAMPLE
.\fusion_live.ps1 -Stop      # only if the fusion map was left running after a lost connection
#>
param(
    [string]$Arena = 'config/arena_live.yaml',          # relative to raptor/UWB
    [string[]]$Set = @(),                                # parameters, e.g. 'mount.tag_offset_m=[0.12,0.0]'
    [ValidateRange(1024,65535)][int]$Port = 8090,
    [string]$PiAddress = '100.67.246.121',
    [string]$Key = "$HOME\.ssh\raptor_logger",
    [switch]$NoImu,
    [switch]$NoUwb,
    [switch]$Stop,
    [switch]$Fetch
)
$ErrorActionPreference = 'Stop'
$target = "raptor@$PiAddress"
$remote = 'raptor/fusion_root'                           # separate from raptor/uwb_cal and raptor/imu_odometry
$options = @('-i', $Key, '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
             '-o', 'ServerAliveInterval=5', '-o', 'ServerAliveCountMax=3')
$root = Split-Path -Parent $PSScriptRoot                 # MehmetAliAkinci

function Stop-Fusion {
    # SIGTERM: a recording still running is closed and marked incomplete. [f] keeps pgrep from matching itself.
    ssh @options $target "pkill -TERM -f '[f]usion_cli.py live' && sleep 2; ! pgrep -f '[f]usion_cli.py live'"
    if ($LASTEXITCODE -eq 0) { Write-Host 'No fusion map is running on the Pi.' }
    elseif ($LASTEXITCODE -eq 255) { Write-Warning 'Cannot reach the Pi. Run .\fusion_live.ps1 -Stop once it is back.' }
    else { Write-Warning 'The fusion map is still running on the Pi.' }
}

# Copy only sessions that are not on the PC yet: a reference entered on the PC is never overwritten.
function Get-Sessions {
    $local = Join-Path $PSScriptRoot 'data/sessions'
    New-Item -ItemType Directory -Force $local | Out-Null
    $names = ssh @options $target "test -d $remote/fusion/data/sessions && ls -1 $remote/fusion/data/sessions || true"
    if ($LASTEXITCODE -ne 0) { throw "Cannot reach the Pi at $PiAddress to fetch the sessions." }
    $new = @($names | Where-Object { $_ -and -not (Test-Path (Join-Path $local $_)) })
    foreach ($name in $new) {
        scp -q -r @options "${target}:$remote/fusion/data/sessions/$name" $local
        if ($LASTEXITCODE -ne 0) { Write-Warning "Could not copy $name"; continue }
        Write-Host "Copied fusion/data/sessions/$name"
    }
    if (-not $new) { Write-Host 'No new sessions on the Pi.' }
}

if ($Stop) { Stop-Fusion; return }
if ($Fetch) { Get-Sessions; return }

$archive = Join-Path ([IO.Path]::GetTempPath()) 'fusion_live.tar'
$stamp = Join-Path ([IO.Path]::GetTempPath()) 'fusion_live_stamp'
$running = $false
$started = $false
Push-Location $root
try {
    $name = Split-Path -Leaf $Arena
    if (-not (Test-Path "raptor/UWB/config/$name")) { throw "There is no raptor/UWB/config/$name" }

    # The tag's serial port can have one reader only. Values typed on the live map page must reach the PC file first.
    $busy = ssh @options $target "pgrep -f '[u]wb_cli.py map live' >/dev/null && echo MAP; test -f raptor/uwb_cal/config/$name.page && echo PAGE; pgrep -f '[f]usion_cli.py live' >/dev/null && echo FUSION; true"
    if ($LASTEXITCODE -ne 0) { throw "Cannot reach the Pi at $PiAddress. Is it on, and is Tailscale connected on both?" }
    if ($busy -contains 'MAP') { throw 'The UWB live map is running on the Pi and holds the serial port. Stop it first: ..\raptor\UWB\live_map.ps1 -Stop' }
    if ($busy -contains 'PAGE') { throw 'Arena values typed on the live map page are not on the PC yet. Run ..\raptor\UWB\live_map.ps1 -Stop first (it copies them).' }
    if ($busy -contains 'FUSION') { throw 'A fusion map is already running on the Pi. Stop it: .\fusion_live.ps1 -Stop' }

    Push-Location raptor/UWB
    python uwb_cli.py map check --config "config/$name"
    $checked = $LASTEXITCODE
    Pop-Location
    if ($checked -ne 0) { throw "Fix raptor/UWB/config/$name first." }
    $setArgs = @(); foreach ($item in $Set) { $setArgs += @('--set', $item) }
    python fusion/fusion_cli.py params @setArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Fix the -Set values first (see the error above).' }

    # Which code runs on the Pi: stored in every session (software.deployed_from).
    $commit = (git -C $root rev-parse HEAD) 2>$null
    $dirty = @(git -C $root status --porcelain -- fusion imu_odometry raptor/UWB/communication raptor/UWB/localization raptor/UWB/ranging raptor/UWB/livemap 2>$null)
    New-Item -ItemType Directory -Force (Join-Path $stamp 'fusion') | Out-Null
    @{ git_commit = "$commit"; git_dirty = ($dirty.Count -gt 0); deployed_utc = (Get-Date).ToUniversalTime().ToString('o');
       from = $env:COMPUTERNAME } | ConvertTo-Json | Set-Content -Encoding ascii (Join-Path $stamp 'fusion/DEPLOYED_VERSION.json')

    # Code only (no data, no tests' caches); the same relative layout as here, so fusion/paths.py holds on the Pi.
    & "$env:SystemRoot\System32\tar.exe" -cf $archive --exclude __pycache__ --exclude 'fusion/data' `
        fusion imu_odometry/odometry.py imu_odometry/recording.py imu_odometry/live.py imu_odometry/simulate.py `
        raptor/UWB/communication raptor/UWB/localization raptor/UWB/ranging raptor/UWB/livemap raptor/UWB/uwb_cli.py `
        raptor/UWB/config/calibration/ACTIVE_PROFILE raptor/UWB/config/calibration/models raptor/UWB/config/calibration/profiles `
        "raptor/UWB/config/$name" -C $stamp fusion/DEPLOYED_VERSION.json
    if ($LASTEXITCODE -ne 0) { throw 'Could not pack the files.' }
    Write-Host "Copying to the Pi ($PiAddress)..."
    scp -q @options $archive "${target}:fusion_live.tar"
    if ($LASTEXITCODE -ne 0) { throw "Cannot reach the Pi at $PiAddress. Is it on, and is Tailscale connected on both?" }

    $command = "mkdir -p $remote && cd $remote && tar xmf ~/fusion_live.tar && rm ~/fusion_live.tar && " +
        "exec python3 fusion/fusion_cli.py live --host $PiAddress --port $Port --arena raptor/UWB/config/$name"
    foreach ($item in $Set) { $command += " --set '$item'" }      # single quotes for the Pi's shell
    if ($NoImu) { $command += ' --no-imu' }
    if ($NoUwb) { $command += ' --no-uwb' }
    Write-Host "Open http://${PiAddress}:$Port/ in the browser. Stop recordings on the page, then Ctrl+C here."
    $running = $true
    $started = $true
    ssh -t @options $target $command
    if ($LASTEXITCODE -ne 255) { $running = $false }   # 255: the connection broke, the map may still run
} finally {
    if ($running) { Stop-Fusion }
    if ($started) {
        try { Get-Sessions } catch { Write-Warning "$_ Fetch them later with .\fusion_live.ps1 -Fetch" }
    }
    Remove-Item $archive -ErrorAction SilentlyContinue
    Remove-Item -Recurse $stamp -ErrorAction SilentlyContinue
    Pop-Location
}
