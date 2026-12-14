$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Python = Join-Path $Root '.venv\Scripts\python.exe'
$Requirements = Join-Path $Root 'requirements.txt'
$Stamp = Join-Path $Root '.venv\.requirements-sha256'

if (!(Test-Path -LiteralPath $Python)) {
    throw "Virtual environment Python was not found: $Python"
}
if (!(Test-Path -LiteralPath $Requirements)) {
    throw "requirements.txt was not found: $Requirements"
}

$CurrentHash = (Get-FileHash -LiteralPath $Requirements -Algorithm SHA256).Hash
$InstalledHash = ''
if (Test-Path -LiteralPath $Stamp) {
    $InstalledHash = (Get-Content -LiteralPath $Stamp -Raw).Trim()
}

if ($InstalledHash -eq $CurrentHash) {
    Write-Host 'Python dependencies are already up to date.' -ForegroundColor DarkGreen
    exit 0
}

Write-Host 'Installing/updating TJAPlaylister dependencies in .venv...' -ForegroundColor Cyan
& $Python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'Could not upgrade pip in the virtual environment.' }
& $Python -m pip install -r $Requirements
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check your internet connection and Python installation.' }
Set-Content -LiteralPath $Stamp -Value $CurrentHash -Encoding ASCII
Write-Host 'Dependencies installed.' -ForegroundColor Green
