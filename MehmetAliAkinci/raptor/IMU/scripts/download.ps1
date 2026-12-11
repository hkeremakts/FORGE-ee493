<#
.SYNOPSIS
Downloads a raw IMU recording from the Raspberry Pi into datasets\raw\<kind>\ of this repository, verifies
its SHA-256 checksums on the Pi and again on this PC, validates it and records it in datasets\manifest.json.
Never overwrites a local folder and never deletes anything on the Pi.

.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\download.ps1
Newest complete ALLAN recording.
.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\download.ps1 -ExperimentId ALLAN_MPU6500_5H_20261212_221500
.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\download.ps1 -List
#>
param(
    [string]$ExperimentId,
    [switch]$List,
    [switch]$IncludeTests,
    [string]$Kind = 'static',
    [string]$PiAddress = '100.67.246.121',
    [string]$User = 'raptor',
    [string]$Key = "$HOME\.ssh\raptor_logger",
    [string]$RemoteDir = 'raptor/IMU'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$target = "$User@$PiAddress"
$options = @('-i', $Key, '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
             '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=4')

function Test-Checksums([string]$folder) {
    $file = Join-Path $folder 'checksums.sha256'
    if (-not (Test-Path $file)) { Write-Warning "no checksums.sha256 in $folder"; return $false }
    $ok = $true
    $listed = @{}
    foreach ($line in Get-Content $file) {
        if (-not $line.Trim()) { continue }
        $parts = $line -split '\s+', 2
        $name = $parts[1].TrimStart('*').Trim()
        $listed[$name] = $true
        $path = Join-Path $folder $name
        if (-not (Test-Path $path)) { Write-Warning "missing file: $name"; $ok = $false; continue }
        $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLower()
        if ($actual -ne $parts[0].ToLower()) { Write-Warning "CHECKSUM MISMATCH: $name"; $ok = $false }
        else { Write-Host "  sha256 OK  $name" }
    }
    foreach ($f in Get-ChildItem -LiteralPath $folder -File) {
        if ($f.Name -ne 'checksums.sha256' -and -not $listed.ContainsKey($f.Name)) {
            Write-Warning "file not covered by checksums: $($f.Name)"
        }
    }
    return $ok
}

# 1. What is on the Pi
$json = ssh @options $target "cd ~/$RemoteDir && .venv/bin/python -m analysis.catalog --kind $Kind"
if ($LASTEXITCODE -eq 255) { throw "Cannot reach the Pi at $PiAddress. Is it on, and is Tailscale connected on both?" }
if ($LASTEXITCODE -ne 0) { throw "Could not list the recordings on the Pi (is ~/$RemoteDir installed?)" }
$catalog = ($json | Out-String) | ConvertFrom-Json
$recordings = @($catalog.recordings)
if ($List) {
    $recordings | Select-Object experiment_id, state, verdict, samples,
        @{n = 'MB'; e = { [math]::Round($_.total_bytes / 1MB, 1) } } | Format-Table -AutoSize
    return
}

# 2. Which one
if ($ExperimentId) {
    $rec = $recordings | Where-Object { $_.experiment_id -eq $ExperimentId } | Select-Object -First 1
    if (-not $rec) { throw "No recording $ExperimentId in ~/$RemoteDir/datasets/raw/$Kind (use -List)" }
} else {
    $rec = $recordings | Where-Object { $_.state -eq 'complete' -and ($IncludeTests -or $_.tag -eq 'ALLAN') } |
        Select-Object -Last 1
    if (-not $rec) { throw "No complete ALLAN recording on the Pi. -List shows all; -ExperimentId picks one." }
}
$id = $rec.experiment_id
Write-Host ""
Write-Host "Experiment:   $id"
Write-Host "State:        $($rec.state)   verdict: $($rec.verdict)   stop: $($rec.stop_reason)"
Write-Host "Started UTC:  $($rec.start_utc)   samples: $($rec.samples)   size: $([math]::Round($rec.total_bytes / 1MB, 1)) MB"
if ($rec.state -eq 'recording') { throw "$id is still being recorded. Wait for its end, or stop it with ./scripts/stop.sh on the Pi." }
if ($rec.state -ne 'complete') { Write-Warning "$id is NOT complete ($($rec.state)). It is downloaded as it is and stays marked incomplete." }
if (-not $rec.has_checksums) {
    throw "$id has no checksums.sha256 (not closed cleanly). On the Pi first run: cd ~/$RemoteDir && .venv/bin/python -m analysis.validate_dataset datasets/raw/$Kind/$id --recover-interrupted"
}

# 3. Integrity on the Pi before copying
Write-Host "Checking checksums on the Pi ..."
ssh @options $target "cd '$($rec.path)' && sha256sum -c --quiet checksums.sha256"
if ($LASTEXITCODE -ne 0) { throw "Checksum verification failed ON THE PI for $id. Nothing was copied." }

# 4. Copy into a .partial folder, verify, then rename
$dest = Join-Path $root "datasets\raw\$Kind\$id"
if (Test-Path -LiteralPath $dest) {
    Write-Host "A local copy exists: $dest"
    if (Test-Checksums $dest) { Write-Host "It is complete and verified; nothing to copy." }
    else { throw "The local copy $dest differs from its checksums. Not overwritten: move it away yourself and run again." }
} else {
    $partial = "$dest.partial"
    if (Test-Path -LiteralPath $partial) {
        Write-Host "Removing an unfinished earlier download: $partial"
        Get-ChildItem -LiteralPath $partial -File | ForEach-Object { $_.IsReadOnly = $false }
        Remove-Item -Recurse -Force -LiteralPath $partial
    }
    New-Item -ItemType Directory -Path $partial -Force | Out-Null
    foreach ($name in $rec.files.PSObject.Properties.Name) {
        $bytes = [double]$rec.files.$name
        $size = if ($bytes -ge 1MB) { '{0:N1} MB' -f ($bytes / 1MB) } else { '{0:N0} KB' -f [math]::Ceiling($bytes / 1KB) }
        Write-Host "Copying $name ($size) ..."
        scp -C @options "${target}:$($rec.path)/$name" (Join-Path $partial $name)
        if ($LASTEXITCODE -ne 0) { throw "Copy of $name failed; the unfinished copy stays in $partial" }
    }
    Write-Host "Checking checksums on this PC ..."
    if (-not (Test-Checksums $partial)) { throw "Checksum verification failed after the copy; kept in $partial for inspection." }
    Move-Item -LiteralPath $partial -Destination $dest
    Get-ChildItem -LiteralPath $dest -File | ForEach-Object { $_.IsReadOnly = $true }   # raw data are immutable
    Write-Host "Saved and verified: $dest (files set read-only)"
}

# 5. Validation report and manifest
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) { Write-Warning "python not found: validation and manifest update skipped. Data are verified and saved."; return }
Push-Location $root
try {
    $report = Join-Path $root "results\$id\validation.json"
    & python -m analysis.validate_dataset $dest --static-checks --report $report
    $code = $LASTEXITCODE
    & python -m analysis.manifest add $dest --source-host $PiAddress --source-path $rec.path --report $report
    if ($LASTEXITCODE -ne 0) { Write-Warning "manifest update failed" }
    if ($code -eq 1) { Write-Warning "Validation reported failures: see $report" }
} finally {
    Pop-Location
}
Write-Host ""
Write-Host "Done: $id"
Write-Host "  data:     $dest"
Write-Host "  report:   $report"
Write-Host "  manifest: $(Join-Path $root 'datasets\manifest.json')"
Write-Host "The original stays on the Pi; nothing was deleted there."
