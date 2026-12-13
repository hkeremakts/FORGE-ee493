<#
.SYNOPSIS
IMU calibration on this PC: profiles, configuration check, startup-bias check, calibrated replay of a recording,
the full calibration study and the tests. Only reads raw recordings; outputs go to datasets\processed\ and
results\calibration_study\. Does not contact the Raspberry Pi and never touches the sensor.

.DESCRIPTION
Commands
  profiles                      list profiles A (raw baseline), B (validated default), C (experimental)
  validate                      check every profile, the mounting and the noise configuration
  show [-Profile B]             print a profile's metadata (C needs -AllowExperimental)
  startup-check <recording>     30 s startup bias and stationarity checks (exit code 2: startup rejected)
  compare <recording>           raw vs calibrated statistics, nothing written
  replay <recording>            write datasets\processed\<id>\<profile>\calibrated.csv + calibration_metadata.json
  noise                         noise model summary (SI units)
  study                         full calibration study -> results\calibration_study\report.md
  test                          every IMU unit test (synthetic data; real-data regression tests skip if data missing)
  regression                    only the real-data regression tests
A <recording> is an experiment tag (IMUSTATICV1), a full experiment id or a folder.

.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 validate
.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 startup-check IMUSTATICV1
.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 replay IMUSTATICV1 -Profile C -AllowExperimental
.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 study -Open
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('profiles', 'validate', 'show', 'startup-check', 'compare', 'replay', 'noise', 'study', 'test', 'regression')]
    [string]$Command = 'validate',
    [Parameter(Position = 1)]
    [string]$Recording,
    [string]$Profile,
    [switch]$AllowExperimental,
    [string]$Mounting,
    [string]$Out,
    [switch]$NoCsv,
    [double]$OffsetS = 0,
    [switch]$Json,
    [switch]$NoFigures,
    [switch]$Open
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
function Resolve-Argument([string]$path) {
    $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($path)
}
function Get-RecordingArgument {
    if (-not $Recording) { throw "$Command needs a recording: experiment tag, experiment id or folder" }
    if (Test-Path $Recording) { return (Resolve-Argument $Recording) }
    return $Recording
}
function Assert-Packages([string[]]$modules) {
    $list = ($modules | ForEach-Object { "'$_'" }) -join ', '
    python -c "import importlib.util as u, sys; sys.exit(any(u.find_spec(m) is None for m in ($list,)))"
    if ($LASTEXITCODE -ne 0) { throw "Missing Python packages: python -m pip install -r `"$root\requirements-analysis.txt`"" }
}

$profileArgs = @()
if ($Profile) { $profileArgs += @('--profile', $Profile) }
if ($AllowExperimental) { $profileArgs += '--allow-experimental' }

switch ($Command) {
    'profiles' { $arguments = @('-m', 'calibration', 'profiles'); $packages = @('yaml') }
    'validate' { $arguments = @('-m', 'calibration', 'validate'); $packages = @('yaml') }
    'noise' { $arguments = @('-m', 'calibration', 'noise'); $packages = @('yaml') }
    'show' {
        $arguments = @('-m', 'calibration', 'show')
        if ($Profile) { $arguments += $Profile }
        if ($AllowExperimental) { $arguments += '--allow-experimental' }
        $packages = @('yaml')
    }
    'startup-check' {
        $arguments = @('-m', 'calibration', 'startup-check', (Get-RecordingArgument)) + $profileArgs
        if ($OffsetS) { $arguments += @('--offset-s', $OffsetS) }
        if ($Json) { $arguments += '--json' }
        $packages = @('yaml')
    }
    { $_ -in 'compare', 'replay' } {
        $arguments = @('-m', 'calibration', $Command, (Get-RecordingArgument)) + $profileArgs
        if ($Mounting) { $arguments += @('--mounting', $Mounting) }
        if ($Out) { $arguments += @('--out', (Resolve-Argument $Out)) }
        if ($NoCsv) { $arguments += '--no-csv' }
        $packages = @('yaml')
    }
    'study' {
        $arguments = @('-m', 'analysis.calibration_study', 'all')
        if ($Out) { $arguments += @('--out', (Resolve-Argument $Out)) }
        if ($NoFigures) { $arguments += '--no-figures' }
        $packages = @('numpy', 'pandas', 'matplotlib', 'yaml')
    }
    'test' { $arguments = @('-m', 'unittest', 'discover', '-s', 'tests', '-t', '.'); $packages = @('yaml') }
    'regression' { $arguments = @('-m', 'unittest', 'tests.test_calibration_regression', '-v'); $packages = @('numpy', 'yaml') }
}

Push-Location $root
try {
    Assert-Packages $packages
    python @arguments
    $code = $LASTEXITCODE
    if ($Command -eq 'study' -and $code -eq 0 -and $Open) {
        $folder = if ($Out) { Resolve-Argument $Out } else { Join-Path $root 'results\calibration_study' }
        Invoke-Item (Join-Path $folder 'report.md')
    }
    if ($Command -eq 'startup-check' -and $code -eq 2) { Write-Warning 'Startup window rejected: the sensor was not stationary or the data were insufficient (see reasons above).' }
    elseif ($code -ne 0) { throw "calibration $Command failed (exit code $code)" }
    exit $code
} finally { Pop-Location }
