<#
.SYNOPSIS
NHC-aided error-state INS (stage S3) on this PC: configuration, offline replay, evaluation, benchmark, simulated live.
.DESCRIPTION
Only reads raw recordings; outputs go to datasets\processed\ and results\nhc_ins\. Does not contact the Raspberry Pi.
Commands: show-config, validate, replay, benchmark, evaluate, report, live-sim, test.
.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\nhc.ps1 evaluate -Open
.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\nhc.ps1 replay IMUSTATICV1 -Mode nhc_zupt_zaru
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('show-config', 'validate', 'replay', 'benchmark', 'evaluate', 'report', 'live-sim', 'test')]
    [string]$Command = 'validate',
    [Parameter(Position = 1)]
    [string]$Recording,
    [ValidateSet('', 'baseline', 'zupt', 'zaru', 'combined', 'nhc', 'nhc_zupt', 'nhc_zaru', 'nhc_zupt_zaru')]
    [string]$Mode = '',
    [string]$Profile,
    [switch]$AllowExperimental,
    [string]$Mounting,
    [string]$Out,
    [string]$Json,
    [switch]$NoCsv,
    [int]$CsvEvery = 1,
    [int]$Runs = 25,
    [string]$Parts,
    [switch]$IncludeLong,
    [switch]$SkipBenchmark,
    [switch]$Quick,
    [switch]$Open
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
function Resolve-Argument([string]$path) {
    $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($path)
}
function Get-RecordingArgument([string]$default) {
    if (-not $Recording) {
        if ($default) { return $default }
        throw "$Command needs a recording: experiment tag, experiment id or folder"
    }
    if (Test-Path $Recording) { return (Resolve-Argument $Recording) }
    return $Recording
}
function Assert-Packages([string[]]$modules) {
    $list = ($modules | ForEach-Object { "'$_'" }) -join ', '
    python -c "import importlib.util as u, sys; sys.exit(any(u.find_spec(m) is None for m in ($list,)))"
    if ($LASTEXITCODE -ne 0) { throw "Missing Python packages: python -m pip install -r `"$root\requirements-analysis.txt`"" }
}

$module = @('-m', 'algorithms.nhc_ins')
$profileArgs = @()
if ($Profile) { $profileArgs += @('--profile', $Profile) }
if ($AllowExperimental) { $profileArgs += '--allow-experimental' }
if ($Mounting) { $profileArgs += @('--mounting', $Mounting) }
$modeArgs = @()
if ($Mode) { $modeArgs += @('--mode', $Mode) }
$packages = @('yaml', 'numpy')

switch ($Command) {
    'show-config' { $arguments = $module + @('show-config') + $modeArgs; $packages = @('yaml') }
    'validate' { $arguments = $module + @('validate'); $packages = @('yaml') }
    'replay' {
        $arguments = $module + @('replay', (Get-RecordingArgument '')) + $modeArgs + $profileArgs
        $arguments += @('--csv-every', $CsvEvery)
        if ($Out) { $arguments += @('--out', (Resolve-Argument $Out)) }
        if ($NoCsv) { $arguments += '--no-csv' }
    }
    'benchmark' {
        $arguments = $module + @('benchmark', (Get-RecordingArgument 'IMUSTATICV1'))
        if ($Json) { $arguments += @('--json', (Resolve-Argument $Json)) }
    }
    'evaluate' {
        $arguments = $module + @('evaluate', '--mc-runs', $Runs)
        if ($Parts) { $arguments += @('--parts', $Parts) }
        if ($IncludeLong) { $arguments += '--include-long' }
        if ($SkipBenchmark) { $arguments += '--skip-benchmark' }
        if ($Quick) { $arguments += '--quick' }
        if ($Out) { $arguments += @('--out', (Resolve-Argument $Out)) }
        $packages = @('numpy', 'matplotlib', 'yaml')
    }
    'report' {
        $arguments = $module + @('report')
        if ($Out) { $arguments += @('--out', (Resolve-Argument $Out)) }
        $packages = @('numpy')
    }
    'live-sim' {
        $arguments = $module + @('live', '--simulate', '--duration-s', '45', '--profile', 'A', '--tag', 'INSNHCSIM') + $modeArgs
    }
    'test' {
        $arguments = @('-m', 'unittest', 'tests.test_nhc_ins', 'tests.test_nhc_s32')
        $packages = @('yaml')
    }
}

Push-Location $root
try {
    Assert-Packages $packages
    python @arguments
    $code = $LASTEXITCODE
    if ($Command -in @('evaluate', 'report') -and $code -eq 0 -and $Open) {
        $folder = if ($Out) { Resolve-Argument $Out } else { Join-Path $root 'results\nhc_ins' }
        Invoke-Item (Join-Path $folder 'report.md')
    }
    if ($code -eq 2) { Write-Warning 'Startup window rejected (the recording does not start with 30 s at rest) or a check failed.' }
    elseif ($code -ne 0) { throw "nhc $Command failed (exit code $code)" }
    exit $code
} finally { Pop-Location }
