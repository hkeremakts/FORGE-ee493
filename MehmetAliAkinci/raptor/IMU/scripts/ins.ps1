<#
.SYNOPSIS
Baseline strapdown INS (stage S1) on this PC: configuration, offline replay of a recording, synthetic suite,
processing benchmark, full evaluation and tests. Only reads raw recordings; outputs go to datasets\processed\ and
results\baseline_ins\. Does not contact the Raspberry Pi and never touches the sensor (live runs on the Pi: ins.sh).

.DESCRIPTION
Commands
  show-config                   INS configuration, frame conventions, dependency status
  validate                      check configs\ins\baseline_ins.yaml
  replay <recording>            navigate a recording -> datasets\processed\<id>\baseline_ins\<profile>\navigation.csv
  synthetic                     20 synthetic scenarios with known truth (simulation)
  benchmark [<recording>]       per-sample processing time on THIS PC (default IMUSTATICV1)
  evaluate                      synthetic + IMUSTATICV1 profiles + rotation recordings + benchmark + figures
                                -> results\baseline_ins\report.md
  live-sim                      live runner against the simulated sensor (no hardware), 45 s
  test                          INS unit tests (real-data tests skip if the recordings are missing)
A <recording> is an experiment tag (IMUSTATICV1), a full experiment id or a folder. -Profile A|B|C (C needs
-AllowExperimental). -Covariance auto|on|off.

.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 replay IMUSTATICV1
.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 replay GZVALP90R2 -Profile C -AllowExperimental -Covariance off
.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 evaluate -AllowExperimental -Open
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('show-config', 'validate', 'replay', 'synthetic', 'benchmark', 'evaluate', 'live-sim', 'test')]
    [string]$Command = 'validate',
    [Parameter(Position = 1)]
    [string]$Recording,
    [string]$Profile,
    [switch]$AllowExperimental,
    [ValidateSet('auto', 'on', 'off')]
    [string]$Covariance = 'auto',
    [string]$Mounting,
    [string]$Out,
    [switch]$NoCsv,
    [int]$CsvEvery = 1,
    [switch]$IncludeLong,
    [switch]$SkipBenchmark,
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

$profileArgs = @()
if ($Profile) { $profileArgs += @('--profile', $Profile) }
if ($AllowExperimental) { $profileArgs += '--allow-experimental' }
if ($Mounting) { $profileArgs += @('--mounting', $Mounting) }

switch ($Command) {
    'show-config' { $arguments = @('-m', 'algorithms.baseline_ins', 'show-config'); $packages = @('yaml') }
    'validate' { $arguments = @('-m', 'algorithms.baseline_ins', 'validate'); $packages = @('yaml') }
    'replay' {
        $arguments = @('-m', 'algorithms.baseline_ins', 'replay', (Get-RecordingArgument '')) + $profileArgs
        $arguments += @('--covariance', $Covariance, '--csv-every', $CsvEvery)
        if ($Out) { $arguments += @('--out', (Resolve-Argument $Out)) }
        if ($NoCsv) { $arguments += '--no-csv' }
        $packages = @('yaml')
    }
    'synthetic' { $arguments = @('-m', 'algorithms.baseline_ins', 'synthetic'); $packages = @('yaml') }
    'benchmark' {
        $arguments = @('-m', 'algorithms.baseline_ins', 'benchmark', (Get-RecordingArgument 'IMUSTATICV1'))
        $packages = @('yaml')
    }
    'evaluate' {
        $arguments = @('-m', 'algorithms.baseline_ins', 'evaluate')
        if ($AllowExperimental) { $arguments += '--allow-experimental' }
        if ($IncludeLong) { $arguments += '--include-long' }
        if ($SkipBenchmark) { $arguments += '--skip-benchmark' }
        if ($Out) { $arguments += @('--out', (Resolve-Argument $Out)) }
        $packages = @('numpy', 'matplotlib', 'yaml')
    }
    'live-sim' {
        $arguments = @('-m', 'algorithms.baseline_ins', 'live', '--simulate', '--duration-s', '45', '--profile', 'A',
            '--covariance', $Covariance, '--tag', 'INSSIM')
        $packages = @('yaml')
    }
    'test' {
        $arguments = @('-m', 'unittest', 'tests.test_ins_core', 'tests.test_ins_pipeline', 'tests.test_ins_covariance',
            'tests.test_ins_synthetic', 'tests.test_ins_replay', 'tests.test_ins_live')
        $packages = @('yaml')
    }
}

Push-Location $root
try {
    Assert-Packages $packages
    python @arguments
    $code = $LASTEXITCODE
    if ($Command -eq 'evaluate' -and $code -eq 0 -and $Open) {
        $folder = if ($Out) { Resolve-Argument $Out } else { Join-Path $root 'results\baseline_ins' }
        Invoke-Item (Join-Path $folder 'report.md')
    }
    if ($Command -eq 'replay' -and $code -eq 2) { Write-Warning 'Startup window rejected: the recording does not start with 30 s at rest.' }
    elseif ($code -ne 0) { throw "ins $Command failed (exit code $code)" }
    exit $code
} finally { Pop-Location }
