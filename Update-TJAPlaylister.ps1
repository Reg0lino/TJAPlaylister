param(
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$Repository = 'Reg0lino/TJAPlaylister'
$Branch = 'main'
$Root = $PSScriptRoot
$ApiUri = "https://api.github.com/repos/$Repository/commits/$Branch"
$StateDirectory = Join-Path $env:LOCALAPPDATA 'Reg0lino\TJAPlaylister'
$StatePath = Join-Path $StateDirectory 'updater-state.json'

function Save-UpdaterState {
    if (!(Test-Path -LiteralPath $StateDirectory)) {
        New-Item -ItemType Directory -Path $StateDirectory -Force | Out-Null
    }
    $script:State | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $StatePath -Encoding UTF8
}

function Show-UpdatePrompt([string]$Message) {
    try {
        Add-Type -AssemblyName System.Windows.Forms
        $Result = [System.Windows.Forms.MessageBox]::Show(
            $Message,
            'TJAPlaylister — Update available',
            [System.Windows.Forms.MessageBoxButtons]::YesNo,
            [System.Windows.Forms.MessageBoxIcon]::Information
        )
        return ($Result -eq [System.Windows.Forms.DialogResult]::Yes)
    }
    catch {
        Write-Host $Message
        $Answer = Read-Host 'Update now? [Y/N]'
        return ($Answer -match '^(y|yes)$')
    }
}

$State = [ordered]@{
    cached_remote_sha = ''
    last_check_utc = ''
    installed_sha = ''
    skipped_sha = ''
}

try {
    if (Test-Path -LiteralPath $StatePath) {
        $Saved = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
        foreach ($Name in @('cached_remote_sha', 'last_check_utc', 'installed_sha', 'skipped_sha')) {
            if ($Saved.PSObject.Properties.Name -contains $Name) {
                $State[$Name] = [string]$Saved.$Name
            }
        }
    }
}
catch {
    Write-Host 'Updater state could not be read; a fresh GitHub check will be performed.' -ForegroundColor DarkYellow
}

$CheckRemote = [bool]$Force -or [string]::IsNullOrWhiteSpace($State.cached_remote_sha)
if (!$CheckRemote -and $State.last_check_utc) {
    try {
        $LastCheck = [DateTimeOffset]::Parse($State.last_check_utc).UtcDateTime
        $CheckRemote = (([DateTime]::UtcNow - $LastCheck).TotalHours -ge 6)
    }
    catch {
        $CheckRemote = $true
    }
}

if ($CheckRemote) {
    try {
        $Headers = @{
            'User-Agent' = 'TJAPlaylister-Updater'
            'Accept' = 'application/vnd.github+json'
        }
        $Latest = Invoke-RestMethod -Uri $ApiUri -Headers $Headers -TimeoutSec 12
        $State.cached_remote_sha = [string]$Latest.sha
        $State.last_check_utc = [DateTime]::UtcNow.ToString('o')
        Save-UpdaterState
    }
    catch {
        Write-Host "GitHub update check unavailable; starting the installed version. $($_.Exception.Message)" -ForegroundColor DarkYellow
        exit 0
    }
}

$RemoteSha = [string]$State.cached_remote_sha
if ([string]::IsNullOrWhiteSpace($RemoteSha)) {
    Write-Host 'No GitHub commit information was returned; starting the installed version.' -ForegroundColor DarkYellow
    exit 0
}

# A Git checkout is updated only when it is on main and has no local modifications.
$GitDirectory = Join-Path $Root '.git'
if (Test-Path -LiteralPath $GitDirectory) {
    $Git = Get-Command git -ErrorAction SilentlyContinue
    if (!$Git) {
        Write-Host 'Git is not installed; automatic update skipped for this checkout.' -ForegroundColor DarkYellow
        exit 0
    }

    $CurrentBranch = (& git -C $Root branch --show-current 2>$null | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or $CurrentBranch -ne $Branch) {
        Write-Host "Automatic updates are enabled only on the '$Branch' branch. Current branch: '$CurrentBranch'." -ForegroundColor DarkYellow
        exit 0
    }

    $Dirty = (& git -C $Root status --porcelain 2>$null | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or $Dirty) {
        Write-Host 'Local Git changes detected. The updater will not overwrite them; commit or stash them first.' -ForegroundColor DarkYellow
        exit 0
    }

    & git -C $Root fetch --quiet origin $Branch
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Git fetch failed; starting the installed version.' -ForegroundColor DarkYellow
        exit 0
    }

    $LocalSha = (& git -C $Root rev-parse HEAD 2>$null | Out-String).Trim()
    $FetchedSha = (& git -C $Root rev-parse "origin/$Branch" 2>$null | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or !$FetchedSha) {
        Write-Host 'Could not determine the fetched Git commit; starting the installed version.' -ForegroundColor DarkYellow
        exit 0
    }
    if ($LocalSha -eq $FetchedSha) {
        Write-Host 'TJAPlaylister is up to date.' -ForegroundColor DarkGreen
        exit 0
    }

    & git -C $Root merge-base --is-ancestor HEAD "origin/$Branch"
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Local Git history is ahead of or diverged from GitHub. No automatic reset or overwrite was attempted.' -ForegroundColor DarkYellow
        exit 0
    }

    $ShortSha = $FetchedSha.Substring(0, [Math]::Min(8, $FetchedSha.Length))
    $Message = "A newer TJAPlaylister build is available ($ShortSha).`n`nUpdate from GitHub now? Your .venv and Songs/playlist data are not replaced."
    if (!(Show-UpdatePrompt $Message)) {
        Write-Host 'Update postponed.' -ForegroundColor DarkYellow
        exit 0
    }

    & git -C $Root pull --ff-only origin $Branch
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Git update did not complete. No hard reset was attempted.' -ForegroundColor Red
        exit 0
    }
    Write-Host 'TJAPlaylister updated from GitHub.' -ForegroundColor Green
    exit 0
}

# Archive installs have no .git directory. Update only an explicit allow-list of
# application files; never touch .venv, user data, playlists, local databases or reports.
if ($State.installed_sha -eq $RemoteSha -or $State.skipped_sha -eq $RemoteSha) {
    Write-Host 'TJAPlaylister is up to date (or this update was previously postponed).' -ForegroundColor DarkGreen
    exit 0
}

$IsFirstSync = [string]::IsNullOrWhiteSpace($State.installed_sha)
$ShortSha = $RemoteSha.Substring(0, [Math]::Min(8, $RemoteSha.Length))
if ($IsFirstSync) {
    $Message = "This installation has not been synced with GitHub yet.`n`nDownload the latest TJAPlaylister files from main ($ShortSha)?`n`nOnly application source, QML, icons and requirements are updated. Your .venv and Songs/playlist data are preserved."
}
else {
    $Message = "A newer TJAPlaylister build is available ($ShortSha).`n`nUpdate application files from GitHub now? Your .venv and Songs/playlist data are preserved."
}

if (!(Show-UpdatePrompt $Message)) {
    $State.skipped_sha = $RemoteSha
    Save-UpdaterState
    Write-Host 'Update postponed. You will be notified when a newer commit is published.' -ForegroundColor DarkYellow
    exit 0
}

$TempRoot = Join-Path $env:TEMP ("TJAPlaylister_Update_" + [Guid]::NewGuid().ToString('N'))
$ArchivePath = Join-Path $TempRoot 'source.zip'
$ExtractPath = Join-Path $TempRoot 'source'
$BackupPath = Join-Path $TempRoot 'backup'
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
$ChangedFiles = New-Object System.Collections.Generic.List[string]

try {
    New-Item -ItemType Directory -Path $ExtractPath -Force | Out-Null
    New-Item -ItemType Directory -Path $BackupPath -Force | Out-Null
    $ArchiveUri = "https://codeload.github.com/$Repository/zip/$RemoteSha"
    Invoke-WebRequest -Uri $ArchiveUri -OutFile $ArchivePath -UseBasicParsing -TimeoutSec 90
    Expand-Archive -LiteralPath $ArchivePath -DestinationPath $ExtractPath -Force

    $SourceRoot = Get-ChildItem -LiteralPath $ExtractPath -Directory | Where-Object {
        Test-Path -LiteralPath (Join-Path $_.FullName 'main.py')
    } | Select-Object -First 1
    if (!$SourceRoot) {
        throw 'The downloaded GitHub archive did not contain the expected project root.'
    }

    foreach ($Relative in $RelativeFiles) {
        $SourceFile = Join-Path $SourceRoot.FullName $Relative
        if (!(Test-Path -LiteralPath $SourceFile -PathType Leaf)) {
            throw "Required update file is missing from GitHub: $Relative"
        }
    }

    foreach ($Relative in $RelativeFiles) {
        $SourceFile = Join-Path $SourceRoot.FullName $Relative
        $DestinationFile = Join-Path $Root $Relative
        $DestinationDirectory = Split-Path -Parent $DestinationFile
        if (!(Test-Path -LiteralPath $DestinationDirectory)) {
            New-Item -ItemType Directory -Path $DestinationDirectory -Force | Out-Null
        }
        if (Test-Path -LiteralPath $DestinationFile) {
            $BackupFile = Join-Path $BackupPath $Relative
            New-Item -ItemType Directory -Path (Split-Path -Parent $BackupFile) -Force | Out-Null
            Copy-Item -LiteralPath $DestinationFile -Destination $BackupFile -Force
        }
        [void]$ChangedFiles.Add($Relative)
        Copy-Item -LiteralPath $SourceFile -Destination $DestinationFile -Force
    }

    $State.installed_sha = $RemoteSha
    $State.skipped_sha = ''
    Save-UpdaterState
    Write-Host "TJAPlaylister updated to $ShortSha." -ForegroundColor Green
}
catch {
    Write-Host "Update failed: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host 'Restoring files changed during this update...' -ForegroundColor DarkYellow
    foreach ($Relative in $ChangedFiles) {
        $BackupFile = Join-Path $BackupPath $Relative
        $DestinationFile = Join-Path $Root $Relative
        if (Test-Path -LiteralPath $BackupFile) {
            Copy-Item -LiteralPath $BackupFile -Destination $DestinationFile -Force
        } elseif (Test-Path -LiteralPath $DestinationFile) {
            Remove-Item -LiteralPath $DestinationFile -Force -ErrorAction SilentlyContinue
        }
    }
    Write-Host 'The launcher will continue with the available local files.' -ForegroundColor DarkYellow
}
finally {
    if (Test-Path -LiteralPath $TempRoot) {
        Remove-Item -LiteralPath $TempRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}
