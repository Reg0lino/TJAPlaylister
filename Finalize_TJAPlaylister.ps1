param(
    [string]$ProjectRoot = 'C:\!CODE\TJAPlaylister'
)

$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path -LiteralPath $ProjectRoot).Path
$Payload = Join-Path $PSScriptRoot 'payload'
$StartSha = ''
$CommitCreated = $false

function Invoke-Git {
    param([Parameter(Mandatory = $true)][string[]]$GitArgs)
    $output = & git -C $Root @GitArgs 2>&1
    $code = $LASTEXITCODE
    if ($code -ne 0) {
        throw "git $($GitArgs -join ' ') failed (exit $code): $($output | Out-String)"
    }
    return ($output | Out-String).Trim()
}

function Move-TrackedFile {
    param(
        [Parameter(Mandatory = $true)][string]$Source,
        [Parameter(Mandatory = $true)][string]$Destination
    )
    $sourcePath = Join-Path $Root $Source
    $destinationPath = Join-Path $Root $Destination
    if (-not (Test-Path -LiteralPath $sourcePath -PathType Leaf)) {
        throw "Expected cleanup source is missing: $Source"
    }
    if (Test-Path -LiteralPath $destinationPath) {
        throw "Cleanup destination already exists: $Destination"
    }
    Invoke-Git -GitArgs @('mv', '--', $Source, $Destination) | Out-Null
}

try {
    $RootFull = [System.IO.Path]::GetFullPath($Root).TrimEnd([System.IO.Path]::DirectorySeparatorChar)
    $PayloadFull = [System.IO.Path]::GetFullPath($Payload).TrimEnd([System.IO.Path]::DirectorySeparatorChar)
    if ($PayloadFull.StartsWith($RootFull + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw 'Extract the entire finalization ZIP outside the project (for example, on your Desktop), then run the script by its full path. This keeps the payload out of Git status.'
    }

    $Required = @(
        '.git', 'main.py', 'README.md', 'qml\Main.qml',
        'tja_playlister_app.py', 'Update-TJAPlaylister.ps1',
        'Run_TJAPlaylister_Tests.py',
        'tests\test_tja_playlister_analysis_store.py'
    )
    foreach ($item in $Required) {
        if (-not (Test-Path -LiteralPath (Join-Path $Root $item))) {
            throw "Required project item is missing: $item"
        }
    }
    foreach ($item in @('.gitignore', 'README.md')) {
        if (-not (Test-Path -LiteralPath (Join-Path $Payload $item) -PathType Leaf)) {
            throw "Finalization payload is incomplete: $item"
        }
    }

    $branch = Invoke-Git -GitArgs @('branch', '--show-current')
    if ($branch -ne 'folder-refacter') {
        throw "Expected branch 'folder-refacter', found '$branch'. Switch to folder-refacter and rerun."
    }
    $dirty = Invoke-Git -GitArgs @('status', '--porcelain', '--untracked-files=all')
    if (-not [string]::IsNullOrWhiteSpace($dirty)) {
        throw "Working tree is not clean. Commit or stash existing changes before finalization:`n$dirty"
    }

    Write-Host 'Fetching current branch references...' -ForegroundColor Cyan
    Invoke-Git -GitArgs @('fetch', 'origin') | Out-Null
    $StartSha = Invoke-Git -GitArgs @('rev-parse', 'HEAD')
    $remoteFeatureSha = Invoke-Git -GitArgs @('rev-parse', 'origin/folder-refacter')
    if ($remoteFeatureSha -ne $StartSha) {
        Invoke-Git -GitArgs @('merge-base', '--is-ancestor', 'origin/folder-refacter', 'HEAD') | Out-Null
    }
    Invoke-Git -GitArgs @('merge-base', '--is-ancestor', 'origin/main', 'HEAD') | Out-Null
    Invoke-Git -GitArgs @('merge-base', '--is-ancestor', '2230afd65ee7cfc00efd52dd27863bcdd3175408', 'HEAD') | Out-Null

    $ArchiveDirs = @(
        'archive\patches\chart-dna',
        'archive\patches\cleanup',
        'archive\patches\catalog-workflow'
    )
    foreach ($relative in $ArchiveDirs) {
        $path = Join-Path $Root $relative
        if (-not (Test-Path -LiteralPath $path -PathType Container)) {
            New-Item -ItemType Directory -Path $path -Force | Out-Null
        }
    }

    Write-Host 'Archiving one-time CHART DNA patchers...' -ForegroundColor Cyan
    $patchers = @(Get-ChildItem -LiteralPath $Root -File -Filter 'Apply_CHART_DNA_*.py')
    if ($patchers.Count -lt 10) {
        throw "Expected the historical CHART DNA patcher set; found only $($patchers.Count) files."
    }
    foreach ($file in $patchers) {
        Move-TrackedFile -Source $file.Name -Destination ("archive\patches\chart-dna\" + $file.Name)
    }

    Write-Host 'Moving obsolete cleanup and patch instructions...' -ForegroundColor Cyan
    Move-TrackedFile -Source 'Cleanup_TJAPlaylister.ps1' -Destination 'archive\patches\cleanup\Cleanup_TJAPlaylister.ps1'
    Move-TrackedFile -Source 'README.txt' -Destination 'archive\patches\cleanup\README.txt'
    Move-TrackedFile -Source 'README_patch.txt' -Destination 'archive\patches\catalog-workflow\README_patch.txt'

    $duplicateRootTest = Join-Path $Root 'test_tja_playlister_analysis_store.py'
    $canonicalTest = Join-Path $Root 'tests\test_tja_playlister_analysis_store.py'
    if (Test-Path -LiteralPath $duplicateRootTest -PathType Leaf) {
        $rootHash = (Get-FileHash -LiteralPath $duplicateRootTest -Algorithm SHA256).Hash
        $canonicalHash = (Get-FileHash -LiteralPath $canonicalTest -Algorithm SHA256).Hash
        if ($rootHash -ne $canonicalHash) {
            throw 'Root-level test_tja_playlister_analysis_store.py differs from tests/ copy. Refusing to remove it.'
        }
        Invoke-Git -GitArgs @('rm', '--', 'test_tja_playlister_analysis_store.py') | Out-Null
    }

    Write-Host 'Applying documentation and ignore updates...' -ForegroundColor Cyan
    foreach ($relative in @('.gitignore', 'README.md', 'CHANGELOG.md', 'TODO.md', 'archive\patches\README.md', 'tests\test_tja_playlister_updater_contract.py')) {
        $source = Join-Path $Payload $relative
        $destination = Join-Path $Root $relative
        if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
            throw "Required payload file is missing: $relative"
        }
        $destinationDir = Split-Path -Parent $destination
        if (-not (Test-Path -LiteralPath $destinationDir -PathType Container)) {
            New-Item -ItemType Directory -Path $destinationDir -Force | Out-Null
        }
        Copy-Item -LiteralPath $source -Destination $destination -Force
    }

    Write-Host 'Updating ZIP updater runtime allow-list...' -ForegroundColor Cyan
    $updaterPath = Join-Path $Root 'Update-TJAPlaylister.ps1'
    $updater = [System.IO.File]::ReadAllText($updaterPath)
    $pattern = '(?s)\$RelativeFiles\s*=\s*@\(.*?\r?\n\)'
    $matches = [regex]::Matches($updater, $pattern)
    if ($matches.Count -ne 1) {
        throw "Expected one updater file allow-list; found $($matches.Count)."
    }
    $newList = @'
$RelativeFiles = @(
    'main.py',
    'tja_playlister_app.py',
    'tja_playlister_audio.py',
    'tja_playlister_batch.py',
    'tja_playlister_catalog.py',
    'tja_playlister_integrity.py',
    'tja_playlister_integrity_audit.py',
    'tja_playlister_source_audit.py',
    'tja_playlister_logic.py',
    'tja_playlister_analysis.py',
    'tja_playlister_analysis_store.py',
    'tja_playlister_analysis_manifest.py',
    'tja_playlister_chart_dna.py',
    'tja_playlister_chart_dna_tags.py',
    'tja_playlister_pattern_actions.py',
    'tja_playlister_pattern_finder.py',
    'qml\Main.qml',
    'qml\PatternFinderWindow.qml',
    'qml\ChartDnaWindow.qml',
    'qml\DnaFlatButton.qml',
    'icon.ico',
    'icon.png',
    'requirements.txt',
    'README.md',
    'CHANGELOG.md',
    'TODO.md',
    'Update-TJAPlaylister.ps1',
    'Install_TJAPlaylister_Dependencies.ps1',
    'Create_Desktop_Shortcut.ps1'
)
'@
    $updated = [regex]::Replace($updater, $pattern, [System.Text.RegularExpressions.MatchEvaluator]{ param($m) $newList }, 1)
    $updated = $updated -replace "`r?`n", "`r`n"
    [System.IO.File]::WriteAllText($updaterPath, $updated, (New-Object System.Text.UTF8Encoding($false)))

    Write-Host 'Running the complete project test suite...' -ForegroundColor Cyan
    $python = Join-Path $Root '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw "Project virtual-environment Python is missing: $python"
    }
    & $python (Join-Path $Root 'Run_TJAPlaylister_Tests.py')
    if ($LASTEXITCODE -ne 0) {
        throw "Test suite failed with exit code $LASTEXITCODE."
    }

    Invoke-Git -GitArgs @('diff', '--check') | Out-Null
    Invoke-Git -GitArgs @('add', '-A') | Out-Null
    Invoke-Git -GitArgs @('commit', '-m', 'Finalize CHART DNA and repository cleanup') | Out-Null
    $CommitCreated = $true

    Write-Host 'Pushing the finalized feature branch...' -ForegroundColor Cyan
    Invoke-Git -GitArgs @('push', 'origin', 'folder-refacter') | Out-Null

    Write-Host 'Fast-forwarding main...' -ForegroundColor Cyan
    & git -C $Root show-ref --verify --quiet refs/heads/main 2>$null
    $mainLocal = ($LASTEXITCODE -eq 0)
    if (-not $mainLocal) {
        Invoke-Git -GitArgs @('switch', '--track', '-c', 'main', 'origin/main') | Out-Null
    } else {
        Invoke-Git -GitArgs @('switch', 'main') | Out-Null
        Invoke-Git -GitArgs @('pull', '--ff-only', 'origin', 'main') | Out-Null
    }
    Invoke-Git -GitArgs @('merge', '--ff-only', 'folder-refacter') | Out-Null
    Invoke-Git -GitArgs @('push', 'origin', 'main') | Out-Null

    Write-Host ''
    Write-Host 'FINALIZATION COMPLETE' -ForegroundColor Green
    Write-Host (Invoke-Git -GitArgs @('log', '-1', '--oneline')) -ForegroundColor Green
    Write-Host 'Current branch: main'
    Write-Host 'Git status:'
    & git -C $Root status --short
}
catch {
    Write-Host "`nFINALIZATION STOPPED: $($_.Exception.Message)" -ForegroundColor Red
    if ($StartSha -and -not $CommitCreated) {
        Write-Host 'Restoring the initially clean working tree...' -ForegroundColor Yellow
        & git -C $Root reset --hard $StartSha | Out-Null
        & git -C $Root clean -fd | Out-Null
    }
    throw
}
