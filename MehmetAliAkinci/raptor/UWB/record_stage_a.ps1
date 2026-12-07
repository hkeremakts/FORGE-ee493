param(
    [Parameter(Mandatory)][ValidatePattern('^[ABC]_[0-9]{3}$')][string]$RunId,
    [ValidateSet('Stand','Floor')][string]$Setup = 'Stand',
    [ValidateRange(1,4)][int]$Anchor = 1
)
$ErrorActionPreference = 'Stop'
$culture = [Globalization.CultureInfo]::InvariantCulture
function Read-Centimetres([string]$Prompt) {
    $value = (Read-Host $Prompt).Trim().Replace(',', '.')
    if ($value -notmatch '^\d+(\.\d+)?$') { throw 'Enter a nonnegative number in cm.' }
    return [double]::Parse($value, $culture)
}
$row = Import-Csv (Join-Path $PSScriptRoot 'docs/T2_A1_field_runs.csv') |
    Where-Object run_id -eq $RunId
if (-not $row) { throw "Missing schedule entry: $RunId" }
if ($row.stage -ne 'A' -and $PSBoundParameters.ContainsKey('Setup')) {
    throw "Stage $($row.stage) uses the setup from the schedule. Omit -Setup."
}
$setupLabel = if ($row.stage -eq 'A') { $Setup } else { $row.setup }
$seconds = [int]$row.duration_s
Write-Host "$RunId | Target horizontal distance: $($row.planned_horizontal_m) m | $setupLabel | $seconds s"
$d = Read-Centimetres 'Measured horizontal antenna separation (cm)'
if ($d -le 0) { throw 'Horizontal separation must be positive.' }
$h1 = Read-Centimetres "A$Anchor antenna height above floor (cm)"
$h2 = Read-Centimetres 'T2 antenna height above floor (cm)'
$surface = Read-Host 'Room, floor material and support'
$ref = [Math]::Sqrt($d*$d + [Math]::Pow($h1-$h2, 2)) / 100
$refText = $ref.ToString('0.000000', $culture)
Write-Host "Antenna-to-antenna reference: $refText m"
$name = 'T2_A{0}_{1}_{2}_{3}' -f $Anchor,$RunId,$setupLabel,(Get-Date -Format 'yyyyMMdd_HHmmss_fff')
$folder = Join-Path $PSScriptRoot 'tests/uwb_single_distance'
$null = New-Item -ItemType Directory -Force -Path $folder
$raw = Join-Path $folder "$name.log"
$report = Join-Path $folder "$name.json"
$record = [ordered]@{run_id=$RunId; setup=$setupLabel; room_surface_support=$surface; horizontal_cm=$d;
    anchor_height_cm=$h1; tag_height_cm=$h2; reference_m=$ref; name=$name; capture_status='pending'}
$metadata = Join-Path $folder "$name.setup.json"
$record | ConvertTo-Json | Set-Content -Encoding UTF8 $metadata
$pi = 'raptor@100.67.246.121'
$remote = '/home/raptor/raptor/uwb'
$port = '/dev/serial/by-id/usb-SEGGER_J-Link_000760231265-if00'
$output = ssh $pi "cd $remote && python3 run_ranging.py --seconds $seconds --reference $refText --name $name --port $port"
$status = $LASTEXITCODE
if ($status -notin @(0,2)) { throw "SSH/recorder exit $status. Run name: $name" }
$summary = ($output -join [Environment]::NewLine) | ConvertFrom-Json
if ($summary.folder -notmatch '^logs/static_ranging/[a-zA-Z0-9_]+$') { throw 'Unexpected recorder folder.' }
$source = "$remote/$($summary.folder)/raw_serial.log"
$record.remote_raw = $source
$record.capture_status = 'captured'
$record | ConvertTo-Json | Set-Content -Encoding UTF8 $metadata
scp "${pi}:$source" $raw
if ($LASTEXITCODE -ne 0) { throw "Transfer failed. The Pi copy is at $source" }
python (Join-Path $PSScriptRoot 'range_report.py') $raw $report --reference-m $refText --anchor $Anchor
$analysisExit = $LASTEXITCODE
if ($analysisExit -eq 2) { Write-Warning 'No valid samples for this anchor. Keep this run and inspect the serial log.' }
elseif ($analysisExit -ne 0) { throw "Report failed. Raw capture: $raw" }
Write-Host "Report: $report"
