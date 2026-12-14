# Build RAPTOR.exe (one folder) with PyInstaller, run its self-test and zip it for the team Google Drive.
#
#   powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1 -Python <venv>\Scripts\python.exe -OutDir D:\raptor_build
#
# The Python environment needs requirements.txt (with the CUDA build of PyTorch, see README.md).
# Output: <OutDir>\dist\RAPTOR\RAPTOR.exe and <OutDir>\RAPTOR_GroundStation_<version>_win64_cuda126.zip
param(
    [string]$Python = "python",
    [string]$OutDir = (Join-Path (Split-Path -Parent $PSScriptRoot) "build")
)
$ErrorActionPreference = "Stop"
$gs = Split-Path -Parent $PSScriptRoot
$weights = Join-Path $gs "..\..\HuseyinKeremAktas\raptor-detection\weights\raptor_yolo26s_round4.pt"
if (-not (Test-Path $weights)) { throw "Model file not found: $weights (git pull?)" }
$env:RAPTOR_WEIGHTS = (Resolve-Path $weights).Path
$version = (& $Python -c "import sys; sys.path.insert(0, r'$gs'); import gs; print(gs.APP_VERSION)").Trim()

Write-Host "== PyInstaller (RAPTOR $version) -> $OutDir"
& $Python -m PyInstaller --noconfirm --clean --log-level WARN --distpath "$OutDir\dist" --workpath "$OutDir\work" `
    (Join-Path $PSScriptRoot "raptor_gs.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

Write-Host "== Self-test of the built exe"
$appDir = Join-Path $OutDir "selftest_appdata"
New-Item -ItemType Directory -Force $appDir | Out-Null
$env:RAPTOR_APP_DIR = $appDir
$p = Start-Process -FilePath "$OutDir\dist\RAPTOR\RAPTOR.exe" -ArgumentList "--selftest" -Wait -PassThru
Remove-Item Env:\RAPTOR_APP_DIR
Get-Content (Join-Path $appDir "last_session.log") | Where-Object { $_ -match "^(PASS|FAIL|SELFTEST)" }
if ($p.ExitCode -ne 0) { throw "Self-test failed (exit $($p.ExitCode)); see $appDir\last_session.log" }

Write-Host "== Zip"
$zip = Join-Path $OutDir "RAPTOR_GroundStation_${version}_win64_cuda126"
& $Python -c "import shutil, sys; shutil.make_archive(sys.argv[1], 'zip', sys.argv[2], 'RAPTOR')" $zip "$OutDir\dist"
if ($LASTEXITCODE -ne 0) { throw "zip failed" }
$size = [math]::Round((Get-Item "$zip.zip").Length / 1GB, 2)
Write-Host "Done: $zip.zip ($size GB)"
