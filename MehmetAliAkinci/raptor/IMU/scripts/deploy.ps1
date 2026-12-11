<#
.SYNOPSIS
Copies the IMU acquisition code from this PC to the Raspberry Pi (~/raptor/IMU) and runs scripts/setup.sh there.
Code only: datasets, results and run files on the Pi are never sent, replaced or deleted.

.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\deploy.ps1
.EXAMPLE
.\MehmetAliAkinci\raptor\IMU\scripts\deploy.ps1 -Test      # also run the software tests on the Pi
#>
param(
    [string]$PiAddress = '100.67.246.121',
    [string]$User = 'raptor',
    [string]$Key = "$HOME\.ssh\raptor_logger",
    [string]$RemoteDir = 'raptor/IMU',
    [switch]$Test
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$target = "$User@$PiAddress"
$options = @('-i', $Key, '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
             '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=4')
$items = @('acquisition', 'drivers', 'analysis', 'calibration', 'algorithms', 'configs', 'scripts', 'tests',
           'README.md', 'RESEARCH.md', 'LOG.md', 'requirements.txt')

# Shell scripts with Windows line endings would not run on the Pi.
$crlf = Get-ChildItem (Join-Path $root 'scripts') -Filter *.sh | Where-Object { (Get-Content -Raw $_.FullName) -match "`r" }
if ($crlf) { throw "CRLF line endings in: $($crlf.Name -join ', '). Re-checkout with the folder's .gitattributes (eol=lf)." }

$probe = ssh @options $target "test -f ~/$RemoteDir/run/current.json && cd ~/$RemoteDir && ./scripts/status.sh | head -n 1 || echo idle"
if ($LASTEXITCODE -eq 255) { throw "Cannot reach the Pi at $PiAddress (Tailscale on? key $Key?)" }
if ("$probe" -like 'RECORDING*') { throw "A recording is running on the Pi ($probe). Deploy after it ends." }

# Build information: which commit this code is, and whether the IMU folder had uncommitted changes.
$commit = (git -C $root rev-parse HEAD 2>$null)
$dirty = [bool](git -C $root status --porcelain -- . 2>$null)
$stage = Join-Path ([IO.Path]::GetTempPath()) ('raptor_imu_deploy_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory $stage | Out-Null
try {
    $info = [ordered]@{
        commit = "$commit".Trim(); dirty = $dirty; deployed_utc = (Get-Date).ToUniversalTime().ToString('o')
        deployed_from = $env:COMPUTERNAME; note = 'dirty = uncommitted changes under MehmetAliAkinci/raptor/IMU at deploy time'
    }
    [IO.File]::WriteAllText((Join-Path $stage 'BUILD_INFO.json'), ($info | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))

    $archive = Join-Path $stage 'imu_code.tar'
    $present = $items | Where-Object { Test-Path (Join-Path $root $_) }
    # Windows' own bsdtar: a GNU tar earlier on PATH (Git for Windows) misreads drive-letter paths.
    $tarExe = Join-Path $env:SystemRoot 'System32\tar.exe'
    if (-not (Test-Path $tarExe)) { $tarExe = 'tar' }
    & $tarExe -cf $archive --exclude '__pycache__' --exclude '*.pyc' -C $root @present -C $stage BUILD_INFO.json
    if ($LASTEXITCODE -ne 0) { throw 'tar failed' }
    scp -q @options $archive "${target}:/tmp/raptor_imu_code.tar"
    if ($LASTEXITCODE -ne 0) { throw 'copy to the Pi failed' }
    $setup = if ($Test) { 'bash scripts/setup.sh --test' } else { 'bash scripts/setup.sh' }
    ssh @options $target "mkdir -p ~/$RemoteDir && tar -xmf /tmp/raptor_imu_code.tar -C ~/$RemoteDir && rm -f /tmp/raptor_imu_code.tar && cd ~/$RemoteDir && $setup"
    if ($LASTEXITCODE -ne 0) { throw 'setup on the Pi failed (see above)' }
} finally {
    Remove-Item -Recurse -Force $stage
}
Write-Host "Deployed commit $($info.commit) (dirty: $dirty) to ${target}:~/$RemoteDir"
