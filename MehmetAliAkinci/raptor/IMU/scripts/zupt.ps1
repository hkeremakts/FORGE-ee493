<#
.SYNOPSIS
ZUPT/ZARU error-state INS (stage S2) on this PC: configuration, offline replay, stationary detector, threshold
derivation, synthetic scenarios, consistency, observability, benchmark, the complete S2 evaluation and the tests.
Only reads raw recordings; outputs go to datasets\processed\ and results\zupt_zaru_ins\. Does not contact the
Raspberry Pi and never touches the sensor (live runs on the Pi: zupt.sh).

.DESCRIPTION
Commands
  show-config                   S2 configuration (thresholds, R, gates), conventions, dependency status
  validate                      check configs\ins\zupt_zaru_ins.yaml and configs\ins\zupt_zaru_partitions.yaml
  replay <recording>            navigate a recording in -Mode baseline|zupt|zaru|combined
                                -> datasets\processed\<id>\zupt_zaru_ins\<profile>\<mode>\navigation.csv
  detect <recording>            stationary detector alone (-DetectorMode gyro|accel|combined, -Csv FILE)
  thresholds                    re-derive the detector thresholds from the DEVELOPMENT partition
  synthetic                     21 labelled synthetic scenarios x 4 modes + oracle and ablations (simulation)
  consistency                   Monte Carlo NEES/NIS (-Runs N)
  observability                 numerical observability rank / null space
  benchmark [<recording>]       per-sample processing time on THIS PC (default IMUSTATICV1)
  evaluate                      COMPLETE STAGE 2 EVALUATION -> results\zupt_zaru_ins\report.md (about 15 min;
                                -IncludeLong adds the 5 h ALLAN replay, about 7 min more)
  report                        rewrite report.md from an existing summary.json (no recomputation)
  live-sim                      live runner against the simulated sensor (no hardware), 45 s, profile A
  test                          S2 unit tests (real-data tests skip if the recordings are missing)

.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 evaluate -Open
.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 replay IMUSTATICV1 -Mode zupt
.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 detect GZVALP90R2 -DetectorMode gyro
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('show-config', 'validate', 'replay', 'detect', 'thresholds', 'synthetic', 'consistency',
        'observability', 'benchmark', 'evaluate', 'report', 'live-sim', 'test')]
    [string]$Command = 'validate',
    [Parameter(Position = 1)]
    [string]$Recording,
    [ValidateSet('', 'baseline', 'zupt', 'zaru', 'combined')]
    [string]$Mode = '',
    [ValidateSet('', 'gyro', 'accel', 'combined')]
    [string]$DetectorMode = '',
    [string]$Profile,
    [switch]$AllowExperimental,
    [string]$Mounting,
    [string]$Out,
    [string]$Csv,
    [string]$Json,
    [switch]$NoCsv,
    [int]$CsvEvery = 1,
    [int]$Runs = 25,
    [string[]]$Only,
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

$module = @('-m', 'algorithms.zupt_zaru_ins')
$profileArgs = @()
if ($Profile) { $profileArgs += @('--profile', $Profile) }
if ($AllowExperimental) { $profileArgs += '--allow-experimental' }
if ($Mounting) { $profileArgs += @('--mounting', $Mounting) }
$modeArgs = @()
if ($Mode) { $modeArgs += @('--mode', $Mode) }
$jsonArgs = @()
if ($Json) { $jsonArgs += @('--json', (Resolve-Argument $Json)) }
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
    'detect' {
        $arguments = $module + @('detect', (Get-RecordingArgument '')) + $profileArgs
        if ($DetectorMode) { $arguments += @('--detector-mode', $DetectorMode) }
        if ($Csv) { $arguments += @('--csv', (Resolve-Argument $Csv)) }
        $packages = @('yaml')
    }
    'thresholds' { $arguments = $module + @('thresholds') + $jsonArgs }
    'synthetic' {
        $arguments = $module + @('synthetic') + $jsonArgs
        if ($Only) { $arguments += @('--only') + $Only }
    }
    'consistency' { $arguments = $module + @('consistency', '--runs', $Runs) + $jsonArgs }
    'observability' { $arguments = $module + @('observability') + $jsonArgs }
    'benchmark' { $arguments = $module + @('benchmark', (Get-RecordingArgument 'IMUSTATICV1')) + $jsonArgs }
    'evaluate' {
        $arguments = $module + @('evaluate', '--mc-runs', $Runs)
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
        $arguments = $module + @('live', '--simulate', '--duration-s', '45', '--profile', 'A', '--tag', 'INSAIDEDSIM') + $modeArgs
    }
    'test' {
        $arguments = @('-m', 'unittest', 'tests.test_zupt_zaru_detector', 'tests.test_zupt_zaru_eskf',
            'tests.test_zupt_zaru_pipeline', 'tests.test_zupt_zaru_evaluation')
        $packages = @('yaml')
    }
}

Push-Location $root
try {
    Assert-Packages $packages
    python @arguments
    $code = $LASTEXITCODE
    if ($Command -in @('evaluate', 'report') -and $code -eq 0 -and $Open) {
        $folder = if ($Out) { Resolve-Argument $Out } else { Join-Path $root 'results\zupt_zaru_ins' }
        Invoke-Item (Join-Path $folder 'report.md')
    }
    if ($code -eq 2) { Write-Warning 'Startup window rejected (the recording does not start with 30 s at rest) or a check failed.' }
    elseif ($code -ne 0) { throw "zupt $Command failed (exit code $code)" }
    exit $code
} finally { Pop-Location }
