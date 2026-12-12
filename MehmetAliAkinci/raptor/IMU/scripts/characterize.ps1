<#
.SYNOPSIS
Characterizes a static IMU recording on this PC: checksums, time series, warm-up, Allan deviation, noise, static drift,
candidate filter parameters. Results: results\<experiment id>\characterization\report.md
Only reads the raw data. Does not contact the Raspberry Pi.

.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\characterize.ps1
Newest complete ALLAN recording in datasets\raw\static.
.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\characterize.ps1 -Recording ALLAN_MPU6500_5H_20261212_025715 -Open
#>
param(
    [string]$Recording,
    [string]$Config,
    [string]$Out,
    [switch]$NoFigures,
    [switch]$Open
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
# Relative paths are meant from the caller's folder, not from the IMU folder where Python runs.
function Resolve-Argument([string]$path) {
    $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($path)
}
$arguments = @('-m', 'analysis.characterize')
if ($Recording) { if (Test-Path $Recording) { $arguments += (Resolve-Argument $Recording) } else { $arguments += $Recording } }
if ($Config) { $arguments += @('--config', (Resolve-Argument $Config)) }
if ($Out) { $arguments += @('--out', (Resolve-Argument $Out)) }
if ($NoFigures) { $arguments += '--no-figures' }

Push-Location $root
try {
    python -c "import importlib.util as u, sys; sys.exit(any(u.find_spec(m) is None for m in ('numpy', 'pandas', 'matplotlib', 'yaml')))"
    if ($LASTEXITCODE -ne 0) { throw "Missing Python packages: python -m pip install -r `"$root\requirements-analysis.txt`"" }
    python @arguments
    if ($LASTEXITCODE -ne 0) { throw "Characterization failed (exit code $LASTEXITCODE)" }
    if ($Open) {
        $folder = if ($Out) { Resolve-Argument $Out } else {
            (Get-ChildItem -Path "$root\results\*\characterization\report.md" | Sort-Object LastWriteTime | Select-Object -Last 1).DirectoryName }
        Invoke-Item (Join-Path $folder 'report.md')
    }
} finally { Pop-Location }
