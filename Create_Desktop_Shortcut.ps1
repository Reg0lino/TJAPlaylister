$ErrorActionPreference = 'Stop'

$Root = $PSScriptRoot
$Launcher = Join-Path $Root 'Launch_TJAPlaylister.bat'
$Icon = Join-Path $Root 'icon.ico'

try {
    if (!(Test-Path -LiteralPath $Launcher -PathType Leaf)) {
        throw "Launcher not found: $Launcher"
    }
    if (!(Test-Path -LiteralPath $Icon -PathType Leaf)) {
        throw "Application icon not found: $Icon"
    }

    # DesktopDirectory follows the user's actual Windows Desktop location,
    # including a redirected or OneDrive-backed Desktop folder.
    $Desktop = [Environment]::GetFolderPath([Environment+SpecialFolder]::DesktopDirectory)
    if ([string]::IsNullOrWhiteSpace($Desktop)) {
        throw 'Windows did not return a Desktop folder path.'
    }
    if (!(Test-Path -LiteralPath $Desktop -PathType Container)) {
        New-Item -ItemType Directory -Path $Desktop -Force | Out-Null
    }

    $ShortcutPath = Join-Path $Desktop 'TJAPlaylister.lnk'
    $CommandProcessor = $env:ComSpec
    if ([string]::IsNullOrWhiteSpace($CommandProcessor)) {
        $CommandProcessor = Join-Path $env:WINDIR 'System32\cmd.exe'
    }

    $Shell = New-Object -ComObject WScript.Shell
    $Shortcut = $Shell.CreateShortcut($ShortcutPath)
    $Shortcut.TargetPath = $CommandProcessor
    $Shortcut.Arguments = '/c ""' + $Launcher + '""'
    $Shortcut.WorkingDirectory = $Root
    $Shortcut.IconLocation = $Icon + ',0'
    $Shortcut.Description = 'Launch TJAPlaylister'
    $Shortcut.WindowStyle = 1
    $Shortcut.Save()

    if (!(Test-Path -LiteralPath $ShortcutPath -PathType Leaf)) {
        throw 'Windows did not create the desktop shortcut.'
    }

    Write-Host "Desktop shortcut ready: $ShortcutPath" -ForegroundColor Green
    exit 0
}
catch {
    Write-Warning "Could not create the TJAPlaylister desktop shortcut: $($_.Exception.Message)"
    exit 1
}
