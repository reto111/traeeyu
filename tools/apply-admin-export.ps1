[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)]
    [string]$ExportFile,
    [switch]$Apply,
    [string]$AnalysesDir = 'data\analyses'
)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot

if (-not (Test-Path $ExportFile)) { Write-Host 'FAIL: file not found' -ForegroundColor Red; exit 1 }

try {
    $bundle = Get-Content $ExportFile -Raw -Encoding UTF8 | ConvertFrom-Json
} catch {
    Write-Host ('FAIL: JSON parse: ' + $_.Exception.Message) -ForegroundColor Red; exit 1
}

$ids = $bundle.PSObject.Properties.Name | Where-Object { $_ -notlike '_*' }
if (-not $ids -or $ids.Count -eq 0) { Write-Host 'WARN: empty bundle' -ForegroundColor Yellow; exit 0 }

Write-Host ('INFO: ' + $ids.Count + ' modifications') -ForegroundColor Cyan
Write-Host ('      target: ' + $repoRoot + '\' + $AnalysesDir)
if (-not $Apply) { Write-Host '      DRY-RUN (add -Apply to write)' -ForegroundColor Yellow }

$toWrite = @()
$alreadySame = 0
$onlyInBundle = 0

foreach ($id in $ids) {
    $tp = Join-Path (Join-Path $repoRoot $AnalysesDir) ($id + '.json')
    $bj = ($bundle.($id) | ConvertTo-Json -Depth 10 -Compress)
    if (Test-Path $tp) {
        $ej = ((Get-Content $tp -Raw -Encoding UTF8 | ConvertFrom-Json) | ConvertTo-Json -Depth 10 -Compress)
        if ($ej -eq $bj) { $alreadySame++; continue }
        $toWrite += @{ Id = $id; Target = $tp; Action = 'overwrite' }
    } else {
        $toWrite += @{ Id = $id; Target = $tp; Action = 'create' }
        $onlyInBundle++
    }
}

if ($alreadySame -gt 0) { Write-Host ('SKIP: ' + $alreadySame + ' same on disk') -ForegroundColor DarkGray }
if ($toWrite.Count -eq 0) { Write-Host 'DONE: all up to date' -ForegroundColor Green; exit 0 }

Write-Host ('PLAN: ' + $toWrite.Count + ' to write (new ' + $onlyInBundle + ')')
Write-Host '--- preview (first 20) ---'
$toWrite | Select-Object -First 20 | ForEach-Object {
    $ic = if ($_.Action -eq 'overwrite') { 'OVER' } else { 'NEW ' }
    Write-Host ('  [' + $ic + '] ' + $_.Id)
}
if ($toWrite.Count -gt 20) { Write-Host ('  ... +' + ($toWrite.Count - 20)) }
Write-Host ''

if (-not $Apply) { Write-Host 'DRY-RUN: no files written. Add -Apply to execute.' -ForegroundColor Yellow; exit 0 }

$backupDir = Join-Path $repoRoot '_backup'
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$bkp = Join-Path $backupDir ('admin-export-' + $ts)
New-Item -ItemType Directory -Force -Path $bkp | Out-Null
($toWrite | Where-Object Action -eq 'overwrite') | ForEach-Object {
    Copy-Item $_.Target (Join-Path $bkp ($_.Id + '.json'))
}
Write-Host ('BACKUP: originals -> ' + $bkp) -ForegroundColor Green

$ok = 0; $fail = 0
foreach ($item in $toWrite) {
    try {
        $dir = Split-Path $item.Target
        if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
        ($bundle.($item.Id) | ConvertTo-Json -Depth 10) | Set-Content $item.Target -Encoding UTF8
        $ok++
    } catch { $fail++ }
}

Write-Host ('DONE: ok=' + $ok + ' fail=' + $fail) -ForegroundColor Green
Write-Host 'Next: git diff data\analyses\ then git commit' -ForegroundColor Cyan
