[CmdletBinding()]
param([string]$ProjectRoot = (Get-Location).Path)

$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path -LiteralPath $ProjectRoot).Path
$Source = Join-Path $PSScriptRoot 'payload\tests\test_tja_playlister_smart_import_ui_contract.py'
$Target = Join-Path $Root 'tests\test_tja_playlister_smart_import_ui_contract.py'
if (-not (Test-Path -LiteralPath $Source -PathType Leaf)) { throw "Patch payload missing: $Source" }
if (-not (Test-Path -LiteralPath (Join-Path $Root 'tja_playlister_app.py') -PathType Leaf)) { throw 'Not a TJAPlaylister project root.' }

$BackupRoot = Join-Path $env:TEMP ('TJAPlaylister_SmartImportUITest_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path (Join-Path $BackupRoot 'tests') -Force | Out-Null
$Existed = Test-Path -LiteralPath $Target -PathType Leaf
if ($Existed) { Copy-Item -LiteralPath $Target -Destination (Join-Path $BackupRoot 'tests\test_tja_playlister_smart_import_ui_contract.py') -Force }

try {
    Copy-Item -LiteralPath $Source -Destination $Target -Force
    $Python = Join-Path $Root '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) { $Python = 'python' }
    Push-Location $Root
    try {
        & $Python '.\Run_TJAPlaylister_Tests.py' 'tests.test_tja_playlister_smart_import_ui_contract'
        if ($LASTEXITCODE -ne 0) { throw 'Updated Smart Import UI contract tests failed.' }
    }
    finally { Pop-Location }
    Write-Host 'Smart Import UI contract test repaired successfully.' -ForegroundColor Green
    Write-Host 'The test now expects unique exact matches to be accepted, not preselected in review.'
    Write-Host "Backup: $BackupRoot"
}
catch {
    if ($Existed) {
        Copy-Item -LiteralPath (Join-Path $BackupRoot 'tests\test_tja_playlister_smart_import_ui_contract.py') -Destination $Target -Force
    } elseif (Test-Path -LiteralPath $Target) {
        Remove-Item -LiteralPath $Target -Force
    }
    throw "Repair rolled back. Original test restored. $($_.Exception.Message)"
}
