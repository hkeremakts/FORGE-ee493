<#
.SYNOPSIS
Copies final_fusion (simple IMU + UWB fusion) to the Raspberry Pi, runs it there and prints the map address.
Ctrl+C stops it. See final_fusion/README.md. Not tested on hardware yet.
.EXAMPLE
.\final_fusion.ps1
.EXAMPLE
.\final_fusion.ps1 -Yaw0 90          # robot's forward axis points along arena +y at start
.EXAMPLE
.\final_fusion.ps1 -Doctor           # only check serial, I2C, arena file on the Pi
.EXAMPLE
.\final_fusion.ps1 -Stop             # only if it was left running after a lost connection
#>
param(
    [string]$Config = 'arena_live.yaml',
    [double]$Yaw0 = 0,
    [ValidateRange(1024,65535)][int]$Port = 8095,
    [string]$PiAddress = '100.67.246.121',
    [string]$Key = "$HOME\.ssh\raptor_logger",
    [string[]]$Set = @(),
    [switch]$NoImu,
    [switch]$Doctor,
    [switch]$Stop
)
$ErrorActionPreference = 'Stop'
$target = "raptor@$PiAddress"
$options = @('-i', $Key, '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
             '-o', 'ServerAliveInterval=5', '-o', 'ServerAliveCountMax=3')
$folder = 'raptor/final_fusion'

function Stop-Fusion {
    # [f] keeps the pattern from matching the shell that runs this very command.
    ssh @options $target "pkill -TERM -f '[f]inal_fusion live' && sleep 2; ! pgrep -f '[f]inal_fusion live'"
    if ($LASTEXITCODE -eq 0) { Write-Host 'final_fusion is not running on the Pi.' }
    elseif ($LASTEXITCODE -eq 255) { Write-Warning 'Cannot reach the Pi. Run .\final_fusion.ps1 -Stop once it is back.' }
    else { Write-Warning 'final_fusion is still running on the Pi.' }
}

if ($Stop) { Stop-Fusion; return }

# Paths below are relative to MehmetAliAkinci/, the folder above this script.
Push-Location (Split-Path -Parent $PSScriptRoot)
$archive = Join-Path ([IO.Path]::GetTempPath()) 'final_fusion.tar'
$running = $false
try {
    if (-not (Test-Path "raptor/UWB/config/$Config")) { throw "There is no raptor/UWB/config/$Config" }

    # Another program that reads the same UWB serial port or IMU would fight with this one.
    $busy = ssh @options $target "pgrep -af '[u]wb_cli.py map live|[f]usion_cli.py|[f]usion.uwb_ins live|[f]inal_fusion live|[r]ecord.py' || true"
    if ($LASTEXITCODE -ne 0) { throw "Cannot reach the Pi at $PiAddress. Is it on, and is Tailscale connected on both?" }
    if ($busy) { throw "Another reader is running on the Pi; stop it first (for the live map: raptor\UWB\live_map.ps1 -Stop):`n$busy" }

    & "$env:SystemRoot\System32\tar.exe" -cf $archive --exclude __pycache__ --exclude final_fusion/data --exclude final_fusion/tests `
        final_fusion raptor/UWB/communication raptor/UWB/localization raptor/UWB/ranging raptor/UWB/livemap raptor/UWB/uwb_cli.py `
        raptor/UWB/config/calibration/ACTIVE_PROFILE raptor/UWB/config/calibration/models raptor/UWB/config/calibration/profiles `
        "raptor/UWB/config/$Config" raptor/UWB/config/arena_demo.yaml Imu_locations/imu_driver.py Imu_locations/i2c_lock.py
    if ($LASTEXITCODE -ne 0) { throw 'Could not pack the files.' }
    Write-Host "Copying to the Pi ($PiAddress)..."
    scp -q @options $archive "${target}:final_fusion.tar"
    if ($LASTEXITCODE -ne 0) { throw "Cannot reach the Pi at $PiAddress." }

    $prefix = "mkdir -p $folder && cd $folder && tar xmf ~/final_fusion.tar && rm ~/final_fusion.tar && "
    if ($Doctor) {
        ssh -t @options $target ($prefix + "python3 -m final_fusion doctor --config raptor/UWB/config/$Config")
        return
    }
    $command = $prefix + "exec python3 -m final_fusion live --host $PiAddress --port $Port " +
        "--config raptor/UWB/config/$Config --yaw0 $Yaw0"
    if ($NoImu) { $command += ' --no-imu' }
    foreach ($item in $Set) { $command += " --set '$item'" }
    Write-Host "Map: http://${PiAddress}:$Port/   Keep the robot still for the first 3 s (IMU calibration)."
    $running = $true
    ssh -t @options $target $command
    # 255 means the connection broke, so it may still be running. Anything else means it has ended.
    if ($LASTEXITCODE -ne 255) { $running = $false }
} finally {
    if ($running) { Stop-Fusion }
    Remove-Item $archive -ErrorAction SilentlyContinue
    Pop-Location
}
