$ErrorActionPreference = "Stop"

$Root = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($Root)) {
    throw "Could not determine the project root from the script location."
}
Set-Location -LiteralPath $Root

$Required = @(
    "main.py",
    "README.md",
    "qml\Main.qml",
    "tja_playlister_app.py"
)
foreach ($relative in $Required) {
    if (-not (Test-Path -LiteralPath (Join-Path $Root $relative) -PathType Leaf)) {
        throw "Required project file is missing: $relative"
    }
}

$MovePlan = New-Object 'System.Collections.Generic.List[object]'
$CompletedMoves = New-Object 'System.Collections.Generic.List[object]'
$CreatedDirs = New-Object 'System.Collections.Generic.List[string]'
$CreatedFiles = New-Object 'System.Collections.Generic.List[string]'
$OriginalBytes = @{}

function Add-Move {
    param(
        [Parameter(Mandatory = $true)][string]$Source,
        [Parameter(Mandatory = $true)][string]$Destination
    )

    if (-not (Test-Path -LiteralPath $Source)) {
        throw "Expected source is missing: $Source"
    }
    if (Test-Path -LiteralPath $Destination) {
        throw "Destination already exists: $Destination"
    }

    $MovePlan.Add([pscustomobject]@{
        Source = $Source
        Destination = $Destination
    })
}

function Count-Text {
    param(
        [Parameter(Mandatory = $true)][string]$Text,
        [Parameter(Mandatory = $true)][string]$Value
    )
    return ([regex]::Matches($Text, [regex]::Escape($Value))).Count
}

function Save-Text {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Content
    )

    if (-not $OriginalBytes.ContainsKey($Path)) {
        $OriginalBytes[$Path] = [System.IO.File]::ReadAllBytes($Path)
    }

    $bytes = [System.IO.File]::ReadAllBytes($Path)
    $hasBom = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
    $encoding = New-Object -TypeName System.Text.UTF8Encoding -ArgumentList @($hasBom)
    [System.IO.File]::WriteAllText($Path, $Content, $encoding)
}

# Validate the three tests that refer to files relative to their own location.
$PathAwareTests = @(
    "test_tja_playlister_batch_catalog_contract.py",
    "test_tja_playlister_category_display.py",
    "test_tja_playlister_warning_contract.py"
)
$TestUpdates = @{}

foreach ($name in $PathAwareTests) {
    $path = Join-Path $Root $name
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Expected path-aware test is missing: $name"
    }

    $content = [System.IO.File]::ReadAllText($path)
    $anchor = 'ROOT = Path(__file__).resolve().parent'
    if ((Count-Text -Text $content -Value $anchor) -ne 1) {
        throw "Unexpected project-root declaration in $name"
    }

    $TestUpdates[$path] = $content.Replace(
        $anchor,
        'ROOT = Path(__file__).resolve().parent.parent'
    )
}

# Update the batch patcher's project-root lookup for its new tools/patches location.
$PatcherPath = Join-Path $Root "Apply_Batch_Catalog_Workflow.py"
if (-not (Test-Path -LiteralPath $PatcherPath -PathType Leaf)) {
    throw "Apply_Batch_Catalog_Workflow.py is missing."
}
$PatcherText = [System.IO.File]::ReadAllText($PatcherPath)
$PatcherAnchor = 'ROOT = Path(__file__).resolve().parent'
if ((Count-Text -Text $PatcherText -Value $PatcherAnchor) -ne 1) {
    throw "Unexpected ROOT declaration in Apply_Batch_Catalog_Workflow.py"
}
$PatcherText = $PatcherText.Replace(
    $PatcherAnchor,
    'ROOT = Path(__file__).resolve().parents[2]'
)

# Prepare the README layout replacement before any files are changed.
$ReadmePath = Join-Path $Root "README.md"
$Readme = [System.IO.File]::ReadAllText($ReadmePath)
if ((Count-Text -Text $Readme -Value "## Project layout") -ne 1) {
    throw "README must contain exactly one Project layout heading."
}
if ((Count-Text -Text $Readme -Value "## Notes") -ne 1) {
    throw "README must contain exactly one Notes heading."
}

$NewLayout = @'
## Project layout

```text
TJAPlaylister/
|-- main.py
|-- tja_playlister_app.py
|-- tja_playlister_audio.py
|-- tja_playlister_batch.py
|-- tja_playlister_catalog.py
|-- tja_playlister_integrity.py
|-- tja_playlister_integrity_audit.py
|-- tja_playlister_logic.py
|-- tja_playlister_source_audit.py
|-- qml/
|   `-- Main.qml
|-- tests/
|   |-- __init__.py
|   `-- test_*.py
|-- tools/
|   `-- patches/
|       |-- Apply_Batch_Catalog_Workflow.py
|       `-- patch_payload/
|-- archive/
|   |-- backups/
|   |   |-- python/
|   |   `-- qml/
|   `-- patches/
|-- Launch_TJAPlaylister.bat
|-- Update-TJAPlaylister.ps1
|-- Install_TJAPlaylister_Dependencies.ps1
|-- Create_Desktop_Shortcut.ps1
|-- requirements.txt
|-- README.md
|-- icon.ico
`-- icon.png
```

'@

if ($Readme.Contains("`r`n")) {
    $newline = "`r`n"
} else {
    $newline = "`n"
}
$NewLayout = $NewLayout.Replace("`r`n", "`n").Replace("`n", $newline)
$start = $Readme.IndexOf("## Project layout", [System.StringComparison]::Ordinal)
$end = $Readme.IndexOf("## Notes", $start, [System.StringComparison]::Ordinal)
if ($start -lt 0 -or $end -le $start) {
    throw "Could not locate README project layout boundaries."
}
$UpdatedReadme = $Readme.Substring(0, $start) + $NewLayout + $Readme.Substring($end)

# Identify files to move. The patch_payload folder is intentionally preserved as-is.
$RootTests = @(Get-ChildItem -LiteralPath $Root -File -Filter "test_*.py")
if ($RootTests.Count -lt 10) {
    throw "Expected at least 10 root-level test files; found $($RootTests.Count)."
}

foreach ($file in $RootTests) {
    Add-Move -Source $file.FullName -Destination (Join-Path $Root ("tests\" + $file.Name))
}

Add-Move -Source (Join-Path $Root "Apply_Batch_Catalog_Workflow.py") -Destination (Join-Path $Root "tools\patches\Apply_Batch_Catalog_Workflow.py")
Add-Move -Source (Join-Path $Root "README_Apply_Patch.txt") -Destination (Join-Path $Root "tools\patches\README_Apply_Patch.txt")
$PatchZip = Join-Path $Root "TJAPlaylister_Batch_Catalog_Workflow_Patch.zip"

if (Test-Path -LiteralPath $PatchZip) {
    Add-Move $PatchZip `
    (Join-Path $Root "tools\patches\TJAPlaylister_Batch_Catalog_Workflow_Patch.zip")
}
else {
    Write-Host "Skipping optional batch patch ZIP; not present."
}
Add-Move -Source (Join-Path $Root "patch_payload") -Destination (Join-Path $Root "tools\patches\patch_payload")

$OldPatchers = @(
    "Apply_Batch_Stage1.ps1",
    "Apply_Batch_Review_UI_and_Last_Playlist_Patch.py",
    "Apply_True_Black_Theme.ps1",
    "Patch-MainQml.ps1"
)
foreach ($name in $OldPatchers) {
    Add-Move -Source (Join-Path $Root $name) -Destination (Join-Path $Root ("archive\patches\" + $name))
}

$PythonBackups = @(Get-ChildItem -LiteralPath $Root -File -Force | Where-Object { $_.Name -match '\.bak(\.|$)' })
foreach ($file in $PythonBackups) {
    Add-Move -Source $file.FullName -Destination (Join-Path $Root ("archive\backups\python\" + $file.Name))
}

$QmlDir = Join-Path $Root "qml"
$QmlBackups = @(Get-ChildItem -LiteralPath $QmlDir -File -Force | Where-Object { $_.Name -match '\.bak(\.|$)' })
foreach ($file in $QmlBackups) {
    Add-Move -Source $file.FullName -Destination (Join-Path $Root ("archive\backups\qml\" + $file.Name))
}

# Verify every destination is still free before making any changes.
foreach ($move in $MovePlan) {
    if (Test-Path -LiteralPath $move.Destination) {
        throw "Destination conflict: $($move.Destination)"
    }
}

Write-Host "Preflight passed. Planned moves: $($MovePlan.Count)" -ForegroundColor Green
Write-Host "Tests: $($RootTests.Count); Python backups: $($PythonBackups.Count); QML backups: $($QmlBackups.Count)"

try {
    $Directories = @(
        "tests",
        "tools",
        "tools\patches",
        "archive",
        "archive\patches",
        "archive\backups",
        "archive\backups\python",
        "archive\backups\qml"
    )

    foreach ($relative in $Directories) {
        $path = Join-Path $Root $relative
        if (-not (Test-Path -LiteralPath $path)) {
            New-Item -ItemType Directory -Path $path | Out-Null
            $CreatedDirs.Add($path)
        }
    }

    foreach ($path in $TestUpdates.Keys) {
        Save-Text -Path $path -Content $TestUpdates[$path]
    }
    Save-Text -Path $PatcherPath -Content $PatcherText
    Save-Text -Path $ReadmePath -Content $UpdatedReadme

    $InitPath = Join-Path $Root "tests\__init__.py"
    if (Test-Path -LiteralPath $InitPath) {
        throw "tests\__init__.py already exists."
    }
    [System.IO.File]::WriteAllText(
        $InitPath,
        '"""TJAPlaylister test suite."""' + [Environment]::NewLine,
        (New-Object -TypeName System.Text.UTF8Encoding -ArgumentList @($false))
    )
    $CreatedFiles.Add($InitPath)

    foreach ($move in $MovePlan) {
        Move-Item -LiteralPath $move.Source -Destination $move.Destination
        $CompletedMoves.Add($move)
    }

    Write-Host ""
    Write-Host "CLEANUP COMPLETED" -ForegroundColor Green
    Write-Host "Moved items: $($CompletedMoves.Count)"
    Write-Host "Current Git status:"
    git status --short
}
catch {
    Write-Host "Cleanup failed. Attempting rollback..." -ForegroundColor Red

    for ($i = $CompletedMoves.Count - 1; $i -ge 0; $i--) {
        $move = $CompletedMoves[$i]
        if (Test-Path -LiteralPath $move.Destination) {
            Move-Item -LiteralPath $move.Destination -Destination $move.Source -Force
        }
    }

    foreach ($path in $OriginalBytes.Keys) {
        [System.IO.File]::WriteAllBytes($path, $OriginalBytes[$path])
    }

    foreach ($path in $CreatedFiles) {
        if (Test-Path -LiteralPath $path) {
            Remove-Item -LiteralPath $path -Force
        }
    }

    for ($i = $CreatedDirs.Count - 1; $i -ge 0; $i--) {
        $path = $CreatedDirs[$i]
        if ((Test-Path -LiteralPath $path) -and -not (Get-ChildItem -LiteralPath $path -Force)) {
            Remove-Item -LiteralPath $path
        }
    }

    throw
}
