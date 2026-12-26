<#
.SYNOPSIS
The real UWB + IMU system. Opens the map page on this PC (http://127.0.0.1:8090/); the sensors, the UWB
solver and the estimators run on the Raspberry Pi. The page opens even when the Pi cannot be reached and
says what failed; it tries again by itself. It never shows demo or recorded data.
Same as: python fusion_cli.py station. Run it from Windows PowerShell on the PC. See YARIN_TEST_PLANI.md.
Ctrl+C stops the program on the Pi too and copies the new sessions to fusion/data/sessions.
.EXAMPLE
.\fusion_live.ps1
.EXAMPLE
.\fusion_live.ps1 -Set 'mount.tag_offset_m=[0.12,0.0]'
.EXAMPLE
.\fusion_live.ps1 -NoImu       # UWB only (the IMU reader is not started on the Pi)
.EXAMPLE
.\fusion_live.ps1 -Fetch       # only copy new sessions from the Pi to this PC
.EXAMPLE
.\fusion_live.ps1 -Stop        # only stop the program on the Pi (e.g. it was left running)
#>
param(
    [string]$Arena = 'config/arena_live.yaml',          # relative to raptor/UWB
    [string[]]$Set = @(),                                # parameters, e.g. 'mount.tag_offset_m=[0.12,0.0]'
    [ValidateRange(1024,65535)][int]$Port = 8090,        # the program on the Pi
    [ValidateRange(1024,65535)][int]$PagePort = 8090,    # the page on this PC (127.0.0.1)
    [string]$PiAddress = '100.67.246.121',
    [string]$Key = "$HOME\.ssh\raptor_logger",
    [string]$ImuProfile = '',                            # calibration profile of this very IMU; none by default
    [switch]$NoImu,
    [switch]$NoUwb,
    [switch]$NoBrowser,
    [switch]$Stop,
    [switch]$Fetch,
    [ValidateSet(2,4)][int]$AccelRangeG = 2
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot                 # MehmetAliAkinci
$arguments = @((Join-Path $PSScriptRoot 'fusion_cli.py'), 'station', '--pi', $PiAddress, '--key', $Key,
               '--port', $Port, '--page-port', $PagePort, '--arena', (Join-Path $root "raptor/UWB/$Arena"))
$arguments += @('--accel-range-g', $AccelRangeG)
foreach ($item in $Set) { $arguments += @('--set', $item) }
if ($ImuProfile) { $arguments += @('--imu-profile', $ImuProfile) }
if ($NoImu) { $arguments += '--no-imu' }
if ($NoUwb) { $arguments += '--no-uwb' }
if ($NoBrowser) { $arguments += '--no-browser' }
if ($Stop) { $arguments += '--stop' }
if ($Fetch) { $arguments += '--fetch' }
& python @arguments
exit $LASTEXITCODE
