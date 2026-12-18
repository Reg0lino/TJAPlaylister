[CmdletBinding()]
param(
    [string]$ProjectRoot = (Get-Location).Path
)

$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path -LiteralPath $ProjectRoot).Path
$AppPath = Join-Path $Root 'tja_playlister_app.py'
$TestPath = Join-Path $Root 'tests\test_tja_playlister_batch_import_flow.py'
if (-not (Test-Path -LiteralPath $AppPath -PathType Leaf)) { throw "Missing project file: $AppPath" }

$BackupRoot = Join-Path $env:TEMP ("TJAPlaylister_BatchFlowFix_{0}" -f [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
Copy-Item -LiteralPath $AppPath -Destination (Join-Path $BackupRoot 'tja_playlister_app.py') -Force
$TestExisted = Test-Path -LiteralPath $TestPath -PathType Leaf
if ($TestExisted) {
    New-Item -ItemType Directory -Path (Join-Path $BackupRoot 'tests') -Force | Out-Null
    Copy-Item -LiteralPath $TestPath -Destination (Join-Path $BackupRoot 'tests\test_tja_playlister_batch_import_flow.py') -Force
}

$Utf8NoBom = [System.Text.UTF8Encoding]::new($false)

function Find-UniqueMarker([string]$Source, [string]$Marker, [string]$Label) {
    $first = $Source.IndexOf($Marker, [System.StringComparison]::Ordinal)
    $last = $Source.LastIndexOf($Marker, [System.StringComparison]::Ordinal)
    if ($first -lt 0 -or $first -ne $last) {
        throw "Expected exactly one '$Label' marker; first=$first last=$last."
    }
    return $first
}

function Find-PreviousMarker([string]$Source, [string]$Marker, [int]$Before, [string]$Label) {
    $index = $Source.LastIndexOf($Marker, $Before, [System.StringComparison]::Ordinal)
    if ($index -lt 0) { throw "Could not locate the preceding '$Label' marker." }
    return $index
}

try {
    $App = [System.IO.File]::ReadAllText($AppPath, [System.Text.Encoding]::UTF8)

    $NewHandler = @'
    def _on_batch_match_finished(self, groups: list) -> None:
        auto_identities: list[str] = []
        seen_auto: set[str] = set()
        review_rows: list[dict[str, Any]] = []
        review_count = 0
        not_found_count = 0

        for group in groups:
            candidates = group.get("candidates") or []
            exact_count = int(group.get("exact_count") or 0)
            exact_candidates = [candidate for candidate in candidates if candidate.get("exact")]

            # Accept one exact, playlistable identity immediately, even when
            # fuzzy alternatives are also present. Do not show it as a checked
            # review candidate; reserve review for genuine ambiguity.
            if exact_count == 1 and len(exact_candidates) == 1:
                candidate = exact_candidates[0]
                identity = str(candidate.get("identity") or "")
                if candidate.get("playlistable") and candidate.get("hash") and identity:
                    if identity not in seen_auto:
                        seen_auto.add(identity)
                        auto_identities.append(identity)
                    continue

            if group.get("status") == "not_found" or not candidates:
                not_found_count += 1
                heading = "NOT FOUND"
            else:
                review_count += 1
                heading = f"REVIEW · {len(candidates)} POSSIBLE MATCHES"

            review_rows.append({
                "kind": "header",
                "query": f"Line {group.get('line_number', '?')}: {group.get('query', '')}",
                "status": heading,
            })
            if not candidates:
                review_rows.append({
                    "kind": "message",
                    "message": "No close matches found in the indexed song catalog.",
                })
                continue

            for candidate in candidates:
                selectable = bool(candidate.get("playlistable") and candidate.get("hash"))
                # Exact matches are handled above when unique. Everything
                # remaining in review starts unchecked; the user decides.
                folders = candidate.get("song_folders") or [
                    candidate.get("song_folder") or "Unknown folder"]
                files = candidate.get("file_names") or candidate.get("file_stems") or []
                comments = candidate.get("comments") or (
                    [candidate.get("comment")] if candidate.get("comment") else [])
                review_rows.append({
                    "kind": "candidate",
                    "query": group.get("query", ""),
                    "status": group.get("status", "review"),
                    "title": candidate.get("title") or "(untitled)",
                    "tja_title": " · ".join(str(value) for value in candidate.get("tja_titles", []) if value),
                    "subtitle": candidate.get("subtitle") or "",
                    "folder": " · ".join(str(value) for value in folders if value),
                    "file_details": " · ".join(str(value) for value in files if value),
                    "comment": " · ".join(str(value) for value in comments if value),
                    "category": " · ".join(str(value) for value in candidate.get("categories", []) if value),
                    "genre": candidate.get("genre") or "",
                    "match_label": candidate.get("match_label") or "Possible match",
                    "match_score": int(candidate.get("match_score") or 0),
                    "selected": False,
                    "selectable": selectable,
                    "already_added": False,
                    "hash": candidate.get("hash") or "",
                    "identity": candidate.get("identity") or "",
                    "duplicate_count": int(candidate.get("duplicate_count") or 1),
                    "title_entry": candidate.get("title") or "",
                    "subtitle_entry": candidate.get("subtitle") or "",
                })

        self._batch_auto_identities = auto_identities

        # When every imported line resolves exactly, populate immediately.
        if not review_rows:
            self.batch_review_model.setRows([])
            self._batch_import_summary = ""
            self.batchReviewChanged.emit()
            self._apply_batch_to_browser(auto_identities, total_queries=len(groups))
            return

        self.batch_review_model.setRows(review_rows)
        self._batch_import_summary = (
            f"{len(groups):,} input entries · {len(auto_identities):,} unique exact match(es) accepted · "
            f"{review_count:,} need review · {not_found_count:,} not found. "
            "Unique exact matches are already accepted; only ambiguous, fuzzy, and missing entries need review."
        )
        self.batchReviewChanged.emit()
        self._set_status(
            f"Batch match complete. {len(auto_identities):,} exact match(es) accepted; "
            f"{review_count + not_found_count:,} entry/entries need review."
        )
        self.batchImportReady.emit()
'@

    # Locate methods by their def declarations, not exact decorator blocks or
    # line endings. Preserve the existing @Slot decorators immediately above.
    $handlerStart = Find-UniqueMarker $App '    def _on_batch_match_finished(' '_on_batch_match_finished'
    $applyDef = Find-UniqueMarker $App '    def applyBatchImportSelections(' 'applyBatchImportSelections'
    if ($applyDef -le $handlerStart) { throw 'Batch handler boundary is out of order.' }
    $applySlot = Find-PreviousMarker $App '    @Slot()' $applyDef '@Slot() before applyBatchImportSelections'
    if ($applySlot -le $handlerStart) { throw 'Invalid batch handler end boundary.' }
    $App = $App.Substring(0, $handlerStart) + $NewHandler + "`r`n" + $App.Substring($applySlot)

    $applyDef = Find-UniqueMarker $App '    def applyBatchImportSelections(' 'applyBatchImportSelections'
    $setCandidateDef = Find-UniqueMarker $App '    def setBatchCandidateSelected(' 'setBatchCandidateSelected'
    if ($setCandidateDef -le $applyDef) { throw 'Batch apply boundary is out of order.' }
    $candidateSlot = Find-PreviousMarker $App '    @Slot(int, bool)' $setCandidateDef '@Slot(int, bool) before setBatchCandidateSelected'
    if ($candidateSlot -le $applyDef) { throw 'Invalid batch apply end boundary.' }

    $NewApplyBlock = @'
    def applyBatchImportSelections(self):  # noqa: N802 - QML API
        chosen_identities = [
            str(row.get("identity") or "")
            for row in self.batch_review_model.rows
            if row.get("kind") == "candidate" and row.get("selected") and row.get("identity")
        ]
        combined: list[str] = []
        seen: set[str] = set()
        for identity in [*self._batch_auto_identities, *chosen_identities]:
            if identity and identity not in seen:
                seen.add(identity)
                combined.append(identity)

        if not combined:
            self._warn("NO MATCHES SELECTED",
                       "No songs have been accepted. Select a candidate to populate the browser.")
            return

        if self._apply_batch_to_browser(combined):
            self.batchImportCompleted.emit()

    def _apply_batch_to_browser(self, identities: list[str], total_queries: int | None = None) -> bool:
        valid_identities: list[str] = []
        seen: set[str] = set()
        for identity in identities:
            if identity in seen:
                continue
            row = self.songs_source.row_for_identity(identity)
            if row and row.get("playlistable"):
                seen.add(identity)
                valid_identities.append(identity)

        if not valid_identities:
            self._warn(
                "NO PLAYLISTABLE MATCHES",
                "The accepted matches no longer resolve to playlistable catalog entries. Refresh the library and retry the import."
            )
            return False

        self.songs_source.clear_selected()
        self.songs_source.set_selected_many(valid_identities, True)
        self._selected_count = sum(bool(row.get("selected")) for row in self._catalog_rows)
        self.selectionChanged.emit()

        # Clear all previous catalog state before applying the batch-only view.
        self.songs_proxy.clear_batch_filter()
        self.songs_proxy.set_search("")
        self.songs_proxy.set_platform("All platforms")
        self.songs_proxy.set_version("All versions")
        self.songs_proxy.set_category("All categories")
        self.songs_proxy.set_show_selected(False)
        self.songs_proxy.set_batch_filter(valid_identities)

        self.filtersChanged.emit()
        self.searchResetRequested.emit()
        self.filterControlsReset.emit()
        self.batchFilterChanged.emit()
        self.visibleCountChanged.emit()
        self.catalogViewReset.emit()
        self._batch_auto_identities = []
        self.batchReviewChanged.emit()

        if total_queries is not None:
            self._set_status(
                f"Automatically accepted {total_queries:,} exact batch entr{'y' if total_queries == 1 else 'ies'}. "
                f"Populated browser with {len(valid_identities):,} unique song(s)."
            )
        else:
            self._set_status(
                f"Populated browser with {len(valid_identities):,} batch-matched song(s). "
                "Previous catalog filters were cleared; search or click × to reset the batch view."
            )
        return True
'@

    $App = $App.Substring(0, $applyDef) + $NewApplyBlock + "`r`n" + $App.Substring($candidateSlot)

    # Syntax-check before writing the application file.
    $Python = Join-Path $Root '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) { $Python = 'python' }
    $TempCheck = Join-Path $BackupRoot 'syntax_check.py'
    [System.IO.File]::WriteAllText($TempCheck, $App, $Utf8NoBom)
    & $Python -m py_compile $TempCheck
    if ($LASTEXITCODE -ne 0) { throw 'Python syntax check failed; original file will be restored.' }

    [System.IO.File]::WriteAllText($AppPath, $App, $Utf8NoBom)
    New-Item -ItemType Directory -Path (Split-Path -Parent $TestPath) -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'payload\tests\test_tja_playlister_batch_import_flow.py') -Destination $TestPath -Force

    Write-Host 'Batch import flow fix applied successfully.' -ForegroundColor Green
    Write-Host 'Unique exact matches are accepted immediately; they are not shown as checked review entries.'
    Write-Host 'Populate Browser clears all prior catalog filters and only closes the review dialog after success.'
    Write-Host "Rollback copies: $BackupRoot"
    Write-Host 'Run: .\.venv\Scripts\python.exe .\Run_TJAPlaylister_Tests.py'
}
catch {
    $Backup = Join-Path $BackupRoot 'tja_playlister_app.py'
    if (Test-Path -LiteralPath $Backup) { Copy-Item -LiteralPath $Backup -Destination $AppPath -Force }
    if ($TestExisted) {
        $TestBackup = Join-Path $BackupRoot 'tests\test_tja_playlister_batch_import_flow.py'
        if (Test-Path -LiteralPath $TestBackup) { Copy-Item -LiteralPath $TestBackup -Destination $TestPath -Force }
    } elseif (Test-Path -LiteralPath $TestPath) {
        Remove-Item -LiteralPath $TestPath -Force
    }
    throw "Batch import flow fix rolled back. Original files restored from $BackupRoot. $($_.Exception.Message)"
}
