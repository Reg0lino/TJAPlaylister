$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$appPath = Join-Path $root "tja_playlister_app.py"
$qmlPath = Join-Path $root "qml\Main.qml"

if (!(Test-Path $appPath) -or !(Test-Path $qmlPath)) {
    throw "Run this script from the TJAPlaylister project root."
}

function Replace-Once {
    param(
        [string]$Source,
        [string]$Old,
        [string]$New,
        [string]$Label
    )

    $Old = $Old.Replace("`r`n", "`n")
    $New = $New.Replace("`r`n", "`n")

    $count = ([regex]::Matches($Source, [regex]::Escape($Old))).Count

    if ($count -ne 1) {
        throw "$Label : expected one matching section, found $count. No files changed."
    }

    return $Source.Replace($Old, $New)
}

function Get-BackupPath {
    param([string]$Path)

    $candidate = "$Path.bak"
    $number = 1

    while (Test-Path -LiteralPath $candidate) {
        $candidate = "$Path.bak.{0:D3}" -f $number
        $number++
    }

    return $candidate
}

# Read and normalize line endings for reliable matching.
$app = [System.IO.File]::ReadAllText($appPath)
$qml = [System.IO.File]::ReadAllText($qmlPath)

$appNewline = if ($app.Contains("`r`n")) { "`r`n" } else { "`n" }
$qmlNewline = if ($qml.Contains("`r`n")) { "`r`n" } else { "`n" }

$app = $app.Replace("`r`n", "`n")
$qml = $qml.Replace("`r`n", "`n")

# Replace the batch worker. It now receives the loaded catalog directly.
$oldWorker = @'
class BatchImportScanWorker(QObject):
    # Refresh the complete Songs catalog and match away from the UI thread.
    finished = Signal(dict, list)
    failed = Signal(str)

    def __init__(self, songs_root: Path, cache_db: Path, text: str):
        super().__init__()
        self.songs_root = songs_root
        self.cache_db = cache_db
        self.text = text

    @Slot()
    def run(self):
        try:
            result = CatalogScanner(self.songs_root, self.cache_db).scan()
            groups = match_batch_titles(self.text, result.get("songs", []), limit=3)
            self.finished.emit(result, groups)
        except Exception as exc:
            self.failed.emit(str(exc))
'@

$newWorker = @'
class BatchImportScanWorker(QObject):
    # Match against a snapshot of the already-loaded catalog; do not rescan.
    finished = Signal(list)
    failed = Signal(str)

    def __init__(self, catalog_rows: list[dict], text: str):
        super().__init__()
        self.catalog_rows = catalog_rows
        self.text = text

    @Slot()
    def run(self):
        try:
            groups = match_batch_titles(self.text, self.catalog_rows, limit=3)
            self.finished.emit(groups)
        except Exception as exc:
            self.failed.emit(str(exc))
'@

$app = Replace-Once $app $oldWorker $newWorker "Batch worker"

# Require an already-loaded catalog instead of checking the Songs directory.
$oldRootCheck = @'
        if not self._songs_root.is_dir():
            self._warn("SONGS FOLDER NOT FOUND", f"The configured Songs folder does not exist: {self._songs_root}. Choose the correct YataiDON Songs folder.")
            return False
'@

$newRootCheck = @'
        if not self._catalog_rows:
            self._warn("CATALOG NOT LOADED", "Run the library scan once before using batch matching. Batch matching reuses the loaded catalog and does not scan folders.")
            return False
'@

$app = Replace-Once $app $oldRootCheck $newRootCheck "Batch catalog check"

$app = Replace-Once $app `
    '        self._set_status(f"Scanning the full Songs folder for {len(queries):,} requested song titles…")' `
    '        self._set_status(f"Matching {len(queries):,} titles against the loaded catalog…")' `
    "Batch status"

$app = Replace-Once $app `
    '        worker = BatchImportScanWorker(self._songs_root, self.cache_path, self._batch_import_text)' `
    '        worker = BatchImportScanWorker([dict(row) for row in self._catalog_rows], self._batch_import_text)' `
    "Batch worker creation"

# The worker now emits only the match groups.
$oldCallback = @'
    @Slot(dict, list)
    def _on_batch_import_scan_finished(self, result: dict, groups: list) -> None:
        # Reuse the fresh full-scan result for the visible catalog as well as matching.
        self._on_scan_finished(result)
'@

$newCallback = @'
    @Slot(list)
    def _on_batch_import_scan_finished(self, groups: list) -> None:
'@

$app = Replace-Once $app $oldCallback $newCallback "Batch completion handler"

# Update the dialog so it describes the new behavior accurately.
$qml = Replace-Once $qml `
    'text: "Paste one song title per line, or load/drop a .txt file. The importer scans the entire installed Songs folder every time."' `
    'text: "Paste one song title per line, or load/drop a .txt file. Matching uses the loaded catalog — no folder rescan."' `
    "Batch dialog explanation"

# Restore the original line-ending style.
$app = $app.Replace("`n", $appNewline)
$qml = $qml.Replace("`n", $qmlNewline)

# Validate Python syntax before backing up or modifying project files.
$tempCheck = Join-Path $env:TEMP "tja_playlister_stage1_syntax_check.py"
[System.IO.File]::WriteAllText(
    $tempCheck,
    $app,
    [System.Text.UTF8Encoding]::new($false)
)

try {
    & py -3 -c "import ast,sys; ast.parse(open(sys.argv[1], encoding='utf-8').read())" $tempCheck

    if ($LASTEXITCODE -ne 0) {
        throw "Python syntax validation failed. No project files changed."
    }
}
finally {
    Remove-Item $tempCheck -Force -ErrorAction SilentlyContinue
}

# Both files are now validated. Create backups before writing either file.
$appBackup = Get-BackupPath $appPath
$qmlBackup = Get-BackupPath $qmlPath

Copy-Item $appPath $appBackup
Copy-Item $qmlPath $qmlBackup

$appTemp = "$appPath.stage1.tmp"
$qmlTemp = "$qmlPath.stage1.tmp"

[System.IO.File]::WriteAllText($appTemp, $app, [System.Text.UTF8Encoding]::new($false))
[System.IO.File]::WriteAllText($qmlTemp, $qml, [System.Text.UTF8Encoding]::new($false))

Move-Item $appTemp $appPath -Force
Move-Item $qmlTemp $qmlPath -Force

Write-Host ""
Write-Host "STAGE 1 APPLIED" -ForegroundColor Green
Write-Host "Batch matching now uses the in-memory catalog."
Write-Host "No CatalogScanner is launched by batch import."
Write-Host ""
Write-Host "Backups:"
Write-Host "  $appBackup"
Write-Host "  $qmlBackup"