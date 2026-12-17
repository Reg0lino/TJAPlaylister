from __future__ import annotations
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]

def once(src: str, old: str, new: str, label: str) -> str:
    n = src.count(old)
    if n != 1:
        raise RuntimeError(f"{label}: expected one anchor, found {n}")
    return src.replace(old, new, 1)

def region(src: str, start: str, end: str, new: str, label: str) -> str:
    a = src.find(start)
    if a < 0:
        raise RuntimeError(f"{label}: start anchor missing")
    b = src.find(end, a + len(start))
    if b < 0:
        raise RuntimeError(f"{label}: end anchor missing")
    return src[:a] + new + src[b:]

def patch_app(src: str) -> str:
    if "# batch_catalog_workflow_v1" in src:
        return src

    # Batch matching becomes an in-memory task; it never launches CatalogScanner.
    worker = '''class BatchMatchWorker(QObject):
    # Match against a snapshot of the already-indexed catalog. No filesystem scan.
    finished = Signal(list)
    failed = Signal(str)

    def __init__(self, text: str, catalog_rows: list[dict[str, Any]]):
        super().__init__()
        self.text = text
        self.catalog_rows = [dict(row) for row in catalog_rows]

    @Slot()
    def run(self):
        try:
            groups = match_batch_titles(self.text, self.catalog_rows, limit=3)
            self.finished.emit(groups)
        except Exception as exc:
            self.failed.emit(str(exc))


'''
    src = region(src, 'class BatchImportScanWorker(QObject):', '\n\nclass TJAPlaylisterBridge(QObject):', worker, 'batch worker replacement')

    # Add independent temporary filter modes to the existing catalog proxy.
    src = once(src,
        '        self.sort_key = "title"\n        self.setDynamicSortFilter(True)\n',
        '        self.sort_key = "title"\n'
        '        self.batch_identities: set[str] | None = None\n'
        '        self.batch_order: dict[str, int] = {}\n'
        '        self.show_selected = False\n'
        '        self.setDynamicSortFilter(True)\n',
        'proxy temporary view state')
    src = once(src,
        '    def set_sort_key(self, value: str) -> None:\n',
        '    def set_batch_filter(self, identities: list[str] | None) -> None:\n'
        '        if identities is None:\n'
        '            self.batch_identities = None\n'
        '            self.batch_order = {}\n'
        '        else:\n'
        '            ordered = list(dict.fromkeys(str(value) for value in identities if value))\n'
        '            self.batch_identities = set(ordered)\n'
        '            self.batch_order = {identity: index for index, identity in enumerate(ordered)}\n'
        '        self.invalidateFilter()\n'
        '        self.sort(-1, Qt.SortOrder.AscendingOrder)\n'
        '        self.sort(0, Qt.SortOrder.AscendingOrder)\n'
        '\n'
        '    def set_show_selected(self, enabled: bool) -> None:\n'
        '        enabled = bool(enabled)\n'
        '        if enabled != self.show_selected:\n'
        '            self.show_selected = enabled\n'
        '            self.invalidateFilter()\n'
        '            self.sort(-1, Qt.SortOrder.AscendingOrder)\n'
        '            self.sort(0, Qt.SortOrder.AscendingOrder)\n'
        '\n'
        '    def set_sort_key(self, value: str) -> None:\n',
        'proxy filter-mode methods')
    src = region(src,
        '    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex):',
        '    @staticmethod\n    def _difficulty_sort_value',
        '''    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex):  # noqa: N802 - Qt API
        model = self.sourceModel()
        if model is None or source_row >= len(model.rows):
            return False
        row = model.rows[source_row]

        # SHOW SELECTED is a global view: it intentionally overrides every filter.
        if self.show_selected:
            return bool(row.get("selected"))

        # Batch mode is another catalog filter, intersected with normal filters.
        if self.batch_identities is not None and str(row.get("identity") or "") not in self.batch_identities:
            return False
        if self.platform != "All platforms" and self.platform not in row.get("ese_platforms", []):
            return False
        if self.version != "All versions" and self.version not in row.get("ese_versions", []):
            return False
        if self.category not in {"All categories", "All Categories"}:
            local_categories = row.get("categories") or [row.get("category", OTHER_CATEGORY)]
            if self.category not in local_categories:
                return False
        if self.query:
            haystack = str(row.get("search_text") or "").casefold()
            tokens = self.query.split()
            if not all(self._fuzzy_token_match(token, haystack) for token in tokens):
                return False
        return True

''',
        'catalog proxy filter modes')
    src = once(src,
        '        return catalog_sort_key(model.rows[left.row()], self.sort_key) < catalog_sort_key(\n'
        '            model.rows[right.row()], self.sort_key\n'
        '        )\n',
        '        left_row = model.rows[left.row()]\n'
        '        right_row = model.rows[right.row()]\n'
        '        if self.batch_identities is not None and not self.show_selected:\n'
        '            left_order = self.batch_order.get(str(left_row.get("identity") or ""), 10**9)\n'
        '            right_order = self.batch_order.get(str(right_row.get("identity") or ""), 10**9)\n'
        '            if left_order != right_order:\n'
        '                return left_order < right_order\n'
        '        return catalog_sort_key(left_row, self.sort_key) < catalog_sort_key(right_row, self.sort_key)\n',
        'batch original input order')

    # Bridge properties and state.
    src = once(src,
        '        self._batch_import_summary = ""\n',
        '        self._batch_import_summary = ""\n'
        '        self._batch_result_count = 0\n',
        'batch result count state')
    src = once(src,
        '    @Property(int, notify=batchReviewChanged)\n'
        '    def batchSelectedCount(self) -> int:  # noqa: N802 - QML API\n'
        '        return len(self._batch_auto_candidates) + self.batch_review_model.selected_count\n',
        '    @Property(int, notify=batchReviewChanged)\n'
        '    def batchSelectedCount(self) -> int:  # noqa: N802 - QML API\n'
        '        return len(self._batch_auto_candidates) + self.batch_review_model.selected_count\n'
        '\n'
        '    @Property(int, notify=batchReviewChanged)\n'
        '    def batchResultCount(self) -> int:  # noqa: N802 - QML API\n'
        '        return self._batch_result_count\n'
        '\n'
        '    @Property(bool, notify=filtersChanged)\n'
        '    def showingSelected(self) -> bool:  # noqa: N802 - QML API\n'
        '        return self.songs_proxy.show_selected\n',
        'batch count and selected-view properties')

    # Clear the temporary batch filter whenever the user explicitly rescans the library.
    src = once(src,
        '    def _on_scan_finished(self, result: dict) -> None:\n'
        '        self._catalog_rows = list(result.get("songs", []))\n',
        '    def _on_scan_finished(self, result: dict) -> None:\n'
        '        self.songs_proxy.set_batch_filter(None)\n'
        '        self.songs_proxy.set_show_selected(False)\n'
        '        self._batch_result_count = 0\n'
        '        self._batch_auto_candidates = []\n'
        '        self.batch_review_model.setRows([])\n'
        '        self.batchReviewChanged.emit()\n'
        '        self.filtersChanged.emit()\n'
        '        self._catalog_rows = list(result.get("songs", []))\n',
        'clear batch view on library refresh')

    # Add filter reset and global selected-only view actions.
    src = once(src,
        '    def _visible_source_rows(self) -> list[dict]:\n',
        '    @Slot()\n'
        '    def toggleShowSelected(self):  # noqa: N802 - QML API\n'
        '        enabled = not self.songs_proxy.show_selected\n'
        '        self.songs_proxy.set_show_selected(enabled)\n'
        '        self.filtersChanged.emit()\n'
        '        self.visibleCountChanged.emit()\n'
        '        self.catalogViewReset.emit()\n'
        '        self._set_status("Showing every selected catalog song, regardless of active filters." if enabled else "Showing the current catalog filters again.")\n'
        '\n'
        '    @Slot()\n'
        '    def resetCatalogFilters(self):  # noqa: N802 - QML API\n'
        '        self.songs_proxy.set_search("")\n'
        '        self.songs_proxy.set_platform("All platforms")\n'
        '        self.songs_proxy.set_version("All versions")\n'
        '        self.songs_proxy.set_category("All categories")\n'
        '        self.songs_proxy.set_sort_key("title")\n'
        '        self.songs_proxy.set_batch_filter(None)\n'
        '        self.songs_proxy.set_show_selected(False)\n'
        '        self._batch_auto_candidates = []\n'
        '        self._batch_result_count = 0\n'
        '        self._batch_import_summary = ""\n'
        '        self.batch_review_model.setRows([])\n'
        '        self.batchReviewChanged.emit()\n'
        '        self.filtersChanged.emit()\n'
        '        self.visibleCountChanged.emit()\n'
        '        self.catalogViewReset.emit()\n'
        '        self._set_status("Catalog filters reset. Existing song selections were kept.")\n'
        '\n'
        '    def _visible_source_rows(self) -> list[dict]:\n',
        'catalog reset and show-selected actions')

    # Match against the existing in-memory catalog snapshot instead of rescanning folders.
    src = region(src,
        '    @Slot(str, result=bool)\n    def analyzeBatchImport',
        '    @Slot(dict, list)\n    def _on_batch_import_scan_finished',
        '''    @Slot(str, result=bool)
    def analyzeBatchImport(self, text: str) -> bool:  # noqa: N802 - QML API
        if self._busy:
            self._warn("ANOTHER TASK IS RUNNING", "Wait for the current operation to finish before starting a batch import.")
            return False
        queries = parse_batch_titles(text)
        if not queries:
            self._warn("NO SONG TITLES FOUND", "Paste one song title per line, or load a plain-text .txt file, before choosing SCAN & MATCH.")
            return False
        if not self._catalog_rows:
            self._warn("CATALOG NOT READY", "Run a library scan first. Batch import matches against the already-loaded catalog and does not scan folders itself.")
            return False

        self._batch_auto_candidates = []
        self._batch_import_text = str(text or "")
        self._busy = True
        self.busyChanged.emit()
        self._set_status(f"Matching {len(queries):,} input title(s) against {len(self._catalog_rows):,} indexed catalog entries…")
        thread = QThread(self)
        worker = BatchMatchWorker(self._batch_import_text, self._catalog_rows)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_batch_import_scan_finished)
        worker.failed.connect(self._on_scan_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_thread_finished)
        self._scan_thread = thread
        self._scan_worker = worker
        thread.start()
        return True

''',
        'batch analysis uses loaded catalog')

    # Review only unresolved entries; exact one-hit matches are kept off the dialog.
    src = region(src,
        '    @Slot(dict, list)\n    def _on_batch_import_scan_finished',
        '    @Slot(int, bool)\n    def setBatchCandidateSelected',
        '''    @Slot(list)
    def _on_batch_import_scan_finished(self, groups: list) -> None:
        review_rows: list[dict[str, Any]] = []
        auto_candidates: list[dict[str, Any]] = []
        auto_seen: set[str] = set()
        exact_auto = 0
        review_count = 0
        not_found_count = 0
        already_in_playlist = {
            (str(entry.get("hash") or ""), str(entry.get("title") or ""), str(entry.get("subtitle") or ""))
            for entry in self._current_entries
        }

        for group in groups:
            status = group["status"]
            candidates = group["candidates"]
            line_number = int(group.get("line_number") or 0)

            if status == "auto":
                exact_auto += 1
                for candidate in candidates:
                    identity = str(candidate.get("identity") or "")
                    if not identity or identity in auto_seen or not candidate.get("hash") or not candidate.get("playlistable"):
                        continue
                    auto_seen.add(identity)
                    queued = dict(candidate)
                    queued["line_number"] = line_number
                    auto_candidates.append(queued)
                continue

            if status == "review":
                review_count += 1
                heading = f"REVIEW · {len(candidates)} POSSIBLE MATCHES"
            else:
                not_found_count += 1
                heading = "NOT FOUND"

            review_rows.append({
                "kind": "header",
                "query": f"Line {line_number}: {group['query']}",
                "status": heading,
                "line_number": line_number,
            })
            if not candidates:
                review_rows.append({
                    "kind": "message",
                    "message": "No close matches found in the indexed Songs catalog.",
                    "line_number": line_number,
                })
                continue

            for candidate in candidates:
                identity = (
                    str(candidate.get("hash") or ""),
                    str(candidate.get("title") or ""),
                    str(candidate.get("subtitle") or ""),
                )
                already_added = identity in already_in_playlist
                selectable = bool(candidate.get("playlistable") and candidate.get("hash"))
                folders = candidate.get("song_folders") or [candidate.get("song_folder") or "Unknown folder"]
                files = candidate.get("file_names") or candidate.get("file_stems") or []
                comments = candidate.get("comments") or ([candidate.get("comment")] if candidate.get("comment") else [])
                review_rows.append({
                    "kind": "candidate",
                    "query": group["query"],
                    "status": status,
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
                    "already_added": already_added,
                    "hash": candidate.get("hash") or "",
                    "identity": candidate.get("identity") or "",
                    "duplicate_count": int(candidate.get("duplicate_count") or 1),
                    "title_entry": candidate.get("title") or "",
                    "subtitle_entry": candidate.get("subtitle") or "",
                    "line_number": line_number,
                })

        self._batch_auto_candidates = auto_candidates
        self.batch_review_model.setRows(review_rows)
        self._batch_import_summary = (
            f"{len(groups):,} input titles · {exact_auto:,} exact matches · "
            f"{review_count:,} need review · {not_found_count:,} not found. "
            "Only problem entries are shown here; resolved matches will appear in the catalog."
        )
        self.batchReviewChanged.emit()
        problem_count = review_count + not_found_count
        if problem_count:
            self._set_status(f"Batch analysis complete. {len(auto_candidates):,} exact match(es) resolved; {problem_count:,} problem input(s) need review.")
            self.batchImportReady.emit()
        else:
            # When every entry is an unambiguous exact hit, put them in the catalog immediately.
            self.applyBatchImportResults()

''',
        'batch result review logic')

    # Convert the dialog action into a catalog population action. Nothing is appended to the right playlist.
    src = region(src,
        '    @Slot()\n    def addBatchImportSelections',
        '    @Slot()\n    def addSelectedSongs',
        '''    @Slot()
    def applyBatchImportResults(self):  # noqa: N802 - QML API
        chosen = list(self._batch_auto_candidates)
        chosen.extend(
            row for row in self.batch_review_model.rows
            if row.get("kind") == "candidate" and row.get("selected")
        )
        chosen.sort(key=lambda row: int(row.get("line_number") or 0))

        catalog_by_identity = {str(row.get("identity") or ""): row for row in self._catalog_rows}
        resolved_identities: list[str] = []
        seen: set[str] = set()
        for candidate in chosen:
            identity = str(candidate.get("identity") or "")
            row = catalog_by_identity.get(identity)
            if not identity or identity in seen or row is None:
                continue
            if not row.get("playlistable") or not row.get("hash"):
                continue
            seen.add(identity)
            resolved_identities.append(identity)

        if not resolved_identities:
            self._warn("NO CATALOG MATCHES SELECTED", "Select at least one valid candidate in the problem review. Exact matches are already resolved automatically.")
            return

        # Selections live on catalog rows, so batch, search and dropdown filters never own them.
        self.songs_source.set_selected_many(resolved_identities, True)
        self._selected_count = sum(bool(row.get("selected")) for row in self._catalog_rows)
        self.selectionChanged.emit()

        # Clear ordinary filters so every returned match is immediately visible.
        self.songs_proxy.set_search("")
        self.songs_proxy.set_platform("All platforms")
        self.songs_proxy.set_version("All versions")
        self.songs_proxy.set_category("All categories")
        self.songs_proxy.set_sort_key("title")
        self.songs_proxy.set_batch_filter(resolved_identities)
        self.songs_proxy.set_show_selected(False)

        self._batch_result_count = len(resolved_identities)
        self._batch_auto_candidates = []
        self.batch_review_model.setRows([])
        self._batch_import_summary = f"{self._batch_result_count:,} matched song(s) are visible and selected in the catalog."
        self.batchReviewChanged.emit()
        self.filtersChanged.emit()
        self.visibleCountChanged.emit()
        self.catalogViewReset.emit()
        self._set_status(f"Batch results loaded: {self._batch_result_count:,} catalog song(s) are visible and selected. Use ADD SELECTED to move them into the playlist.")
        self.batchImportCompleted.emit()

''',
        'apply batch results to catalog')

    return src + "\n# batch_catalog_workflow_v1\n"


def patch_qml(src: str) -> str:
    if "batch_catalog_workflow_v1" in src:
        return src
    # Dark monochrome accents with restrained red focus/selection.
    src = once(src, '    property color blue: "#57B8CA"\n', '    property color blue: "#626262"\n', 'remove cyan accent')
    src = src.replace('$1<font color="#57B8CA"><b>$2</b></font>', '$1<font color="#EE6F5E"><b>$2</b></font>')
    src = src.replace('"#18232c"', '"#171717"').replace('"#111a21"', '"#151515"')
    src = src.replace('border.color: parent.activeFocus ? window.blue : window.line', 'border.color: parent.activeFocus ? window.taikoRed : window.line')
    src = src.replace('color: highlighted ? "#1b2b39" : "#090c0f"', 'color: highlighted ? "#241416" : "#090909"')

    # Root-level helpers keep UI controls synchronized without changing selections.
    helper = '''
    function clearCatalogFilterControls() {
        searchField.text = ""
        searchDebounce.stop()
        platformFilterCombo.currentIndex = 0
        versionFilterCombo.currentIndex = 0
        categoryFilterCombo.currentIndex = 0
        catalogSortCombo.currentIndex = 0
    }

    function resetCatalogView() {
        clearCatalogFilterControls()
        bridge.resetCatalogFilters()
    }
'''
    src = once(src,
        '    function categoryDisplayName(value) {\n',
        helper + '\n    function categoryDisplayName(value) {\n',
        'catalog filter UI helpers')

    # Batch input popup: no blue border or selection outline.
    src = src.replace('title: \"BATCH ADD SONGS\"', 'title: \"BATCH IMPORT TO CATALOG\"')
    src = src.replace('text: bridge.isBusy ? \"SCANNING…\" : \"SCAN & MATCH\"', 'text: bridge.isBusy ? \"MATCHING…\" : \"MATCH CATALOG\"')
    src = src.replace('text: \"BATCH ADD\"\n                                accent: window.blue\n                                ToolTip.text: \"Paste a plain-text title list or load/drop a .txt file, then review matches.\"',
                      'text: \"BATCH IMPORT\"\n                                accent: window.line\n                                ToolTip.text: \"Match a plain-text list against the indexed catalog. Resolved songs are checked on the left; nothing enters the playlist until ADD SELECTED.\"')
    src = src.replace('text: "Paste one song title per line, or load/drop a .txt file. The importer scans the entire installed Songs folder every time."',
                      'text: "Paste one song title per line, or load/drop a .txt file. Matches are checked against the currently indexed catalog."')
    src = src.replace('accent: window.blue\n                    onClicked: batchTextFileDialog.open()', 'accent: window.line\n                    onClicked: batchTextFileDialog.open()')
    src = src.replace('border.color: window.blue\n                border.width: 1\n                ScrollView {', 'border.color: "#292929"\n                border.width: 1\n                ScrollView {')
    src = src.replace('selectionColor: window.blue', 'selectionColor: window.taikoRed')

    # Problem dialog remains compact and genuinely problem-only; speed up both wheel and flick.
    src = src.replace('title: "REVIEW BATCH MATCHES"', 'title: "REVIEW PROBLEM ENTRIES"')
    src = src.replace('maximumFlickVelocity: 28000', 'maximumFlickVelocity: 52000')
    src = src.replace('flickDeceleration: 6500', 'flickDeceleration: 2600')
    src = src.replace('event.pixelDelta.y * 4.0 : event.angleDelta.y * 4.2', 'event.pixelDelta.y * 6.5 : event.angleDelta.y * 6.0')
    # Add source-folder action to each candidate card, right before the match metadata.
    src = once(src,
        '                                ColumnLayout {\n                                    Layout.preferredWidth: 116\n                                    spacing: 3\n                                    Text {\n                                        Layout.fillWidth: true\n                                        text: model.match_label\n',
        '                                SongActionButton {\n'
        '                                    glyph: "📂"\n'
        '                                    accent: "#666666"\n'
        '                                    enabled: model.identity.length > 0\n'
        '                                    ToolTip.text: "Open this candidate’s source folder in Explorer"\n'
        '                                    onClicked: bridge.openSongFolder(model.identity)\n'
        '                                }\n'
        '                                ColumnLayout {\n'
        '                                    Layout.preferredWidth: 116\n'
        '                                    spacing: 3\n'
        '                                    Text {\n'
        '                                        Layout.fillWidth: true\n'
        '                                        text: model.match_label\n',
        'batch candidate folder action')

    # Custom checkbox indicator prevents platform-blue focus/selection styling.
    src = once(src,
        '                                CheckBox {\n'
        '                                    Layout.preferredWidth: 34\n'
        '                                    checked: model.selected\n'
        '                                    enabled: model.selectable\n'
        '                                    onToggled: bridge.setBatchCandidateSelected(index, checked)\n'
        '                                }\n',
        '                                CheckBox {\n'
        '                                    id: batchCandidateCheck\n'
        '                                    Layout.preferredWidth: 34\n'
        '                                    checked: model.selected\n'
        '                                    enabled: model.selectable\n'
        '                                    indicator: Rectangle {\n'
        '                                        implicitWidth: 19\n'
        '                                        implicitHeight: 19\n'
        '                                        x: (batchCandidateCheck.width - width) / 2\n'
        '                                        y: (batchCandidateCheck.height - height) / 2\n'
        '                                        color: "#050505"\n'
        '                                        border.color: batchCandidateCheck.checked ? window.taikoRed : "#505050"\n'
        '                                        border.width: 1\n'
        '                                        Text { anchors.centerIn: parent; text: batchCandidateCheck.checked ? "✓" : ""; color: window.taikoRed; font.bold: true; font.pixelSize: 15 }\n'
        '                                    }\n'
        '                                    contentItem: Item { }\n'
        '                                    onToggled: bridge.setBatchCandidateSelected(index, checked)\n'
        '                                }\n',
        'dark batch checkboxes')

    # The review dialog only opens when there are problem rows; do not keep a success-list fallback.
    empty_state = """                Text {
                    anchors.centerIn: parent
                    visible: batchReviewList.count === 0
                    text: "NO PROBLEM ENTRIES\\nAll inputs were resolved automatically."
                    color: "#a0a0a0"
                    font.pixelSize: Math.round(14 * window.baseFontScale)
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
"""
    src = src.replace(empty_state, "")

    # The review action now populates the catalog; it never touches the playlist.
    src = src.replace('text: bridge.batchSelectedCount + " READY TO ADD"', 'text: bridge.batchSelectedCount + " MATCHES TO SHOW"')
    src = src.replace('text: "ADD TO PLAYLIST  →"\n                    accent: window.taikoRed\n                    enabled: bridge.batchSelectedCount > 0\n                    onClicked: bridge.addBatchImportSelections()',
                      'text: "SHOW IN CATALOG  →"\n                    accent: window.taikoRed\n                    enabled: bridge.batchSelectedCount > 0\n                    onClicked: bridge.applyBatchImportResults()')

    # Search row holds the total selection count and global RESET.
    src = region(src,
        '                        DarkField {\n                            id: searchField\n',
        '\n\n                        RowLayout {\n                            Layout.fillWidth: true\n                            spacing: 7\n                            DarkCombo {',
        '''                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 9
                            DarkField {
                                id: searchField
                                Layout.fillWidth: true
                                placeholderText: "⌕   Search title, artist, genre, version or folder…"
                                onTextChanged: searchDebounce.restart()
                                ToolTip.text: "Search activates after 3 characters. Matches title, subtitle, genre, folder and ESE version metadata."
                            }
                            Text {
                                text: bridge.selectedCount + " SELECTED"
                                color: window.coral
                                font.pixelSize: Math.round(15 * window.baseFontScale)
                                font.bold: true
                                font.letterSpacing: 0.5
                                horizontalAlignment: Text.AlignRight
                                Layout.minimumWidth: 112
                            }
                            FlatButton {
                                text: "RESET"
                                accent: window.line
                                quiet: true
                                ToolTip.text: "Clear search and dropdown filters, remove the batch filter, and show the full catalog. Selections are kept."
                                onClicked: window.resetCatalogView()
                            }
                        }
''',
        'catalog search and reset toolbar')

    # Give filter controls IDs so RESET can restore their visible state.
    src = once(src, '                            DarkCombo {\n                                Layout.fillWidth: true\n                                model: bridge.platformOptions\n',
                    '                            DarkCombo {\n                                id: platformFilterCombo\n                                Layout.fillWidth: true\n                                model: bridge.platformOptions\n', 'platform combo ID')
    src = once(src, '                            DarkCombo {\n                                Layout.fillWidth: true\n                                model: bridge.versionOptions\n',
                    '                            DarkCombo {\n                                id: versionFilterCombo\n                                Layout.fillWidth: true\n                                model: bridge.versionOptions\n', 'version combo ID')
    src = once(src, '                            DarkCombo {\n                                Layout.fillWidth: true\n                                model: bridge.categoryOptions\n',
                    '                            DarkCombo {\n                                id: categoryFilterCombo\n                                Layout.fillWidth: true\n                                model: bridge.categoryOptions\n', 'category combo ID')
    src = once(src, '                            DarkCombo {\n                                Layout.preferredWidth: 190\n                                model: ["Title", "Artist / Subtitle", "Last Modified", "Category", "Genre", "ESE Version", "Song Folder", "Difficulty (hardest first)"]\n',
                    '                            DarkCombo {\n                                id: catalogSortCombo\n                                Layout.preferredWidth: 190\n                                model: ["Title", "Artist / Subtitle", "Last Modified", "Category", "Genre", "ESE Version", "Song Folder", "Difficulty (hardest first)"]\n', 'sort combo ID')

    # Move selected count out of the crowded bottom action row.
    src = once(src,
        '                            Text {\n'
        '                                text: bridge.selectedCount + " SELECTED"\n'
        '                                color: window.taikoRed\n'
        '                                font.pixelSize: Math.round(10 * window.baseFontScale)\n'
        '                                font.bold: true\n'
        '                            }\n',
        '',
        'remove duplicate selected count')
    # Show-selected toggle is global and remains separate from add-to-playlist.
    src = once(src,
        '                            FlatButton {\n'
        '                                text: "DESELECT ALL"\n',
        '                            FlatButton {\n'
        '                                text: bridge.showingSelected ? "BACK TO CATALOG" : "SHOW SELECTED"\n'
        '                                accent: bridge.showingSelected ? window.taikoRed : window.line\n'
        '                                quiet: !bridge.showingSelected\n'
        '                                enabled: bridge.selectedCount > 0 || bridge.showingSelected\n'
        '                                ToolTip.text: "Show every selected catalog song, even when hidden by search or dropdown filters."\n'
        '                                onClicked: bridge.toggleShowSelected()\n'
        '                            }\n'
        '                            FlatButton {\n'
        '                                text: "DESELECT ALL"\n',
        'show selected catalog button')

    # Keep batch totals on the bottom information card, not beside search.
    src = once(src,
        '                        text: window.summaryWithHighlightedTjaCount(bridge.summary)\n',
        '                        text: (bridge.batchResultCount > 0 ? \'<font color="#EE6F5E"><b>BATCH RESULTS · \' + bridge.batchResultCount.toLocaleString(Qt.locale(), "f", 0) + \' MATCHED</b></font>   ·   \' : "") + window.summaryWithHighlightedTjaCount(bridge.summary)\n',
        'batch count in footer card')

    # Applying a batch clears the visible search/dropdown controls but not selections.
    src = once(src,
        '                function onBatchImportCompleted() { batchReviewDialog.close() }\n',
        '                function onBatchImportCompleted() { batchReviewDialog.close(); window.clearCatalogFilterControls() }\n',
        'batch completion UI sync')

    # Mark QML as upgraded for safe re-application detection.
    return src + '\n// batch_catalog_workflow_v1\n'


def _read_source(path: Path) -> tuple[str, bool, str]:
    raw = path.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    newline = "\r\n" if b"\r\n" in raw else "\n"
    return text.replace("\r\n", "\n"), has_bom, newline


def _write_source(path: Path, text: str, has_bom: bool, newline: str) -> None:
    output = text.replace("\n", newline)
    data = output.encode("utf-8")
    if has_bom:
        data = b"\xef\xbb\xbf" + data
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_bytes(data)
    temp.replace(path)


def main() -> None:
    app_path = ROOT / "tja_playlister_app.py"
    qml_path = ROOT / "qml" / "Main.qml"
    batch_path = ROOT / "tja_playlister_batch.py"
    if not app_path.is_file() or not qml_path.is_file() or not batch_path.is_file():
        raise SystemExit(
            "Run this patcher from the TJAPlaylister project root. "
            "The existing Batch Import feature must already be installed."
        )

    app, app_bom, app_newline = _read_source(app_path)
    qml, qml_bom, qml_newline = _read_source(qml_path)
    if "# batch_catalog_workflow_v1" in app and "batch_catalog_workflow_v1" in qml:
        print("Batch catalog workflow is already installed; no files changed.")
        return
    if "_batch_auto_candidates" not in app or "class BatchImportScanWorker" not in app:
        raise SystemExit(
            "The installed batch-import version is not the expected review-enabled version. "
            "No files were changed. Please confirm the previous Batch Review patch is applied."
        )
    if "batch_catalog_workflow_v1" in app or "batch_catalog_workflow_v1" in qml:
        raise SystemExit("A partial batch-catalog patch marker was found. No files were changed.")

    new_app = patch_app(app)
    new_qml = patch_qml(qml)

    # Validate Python syntax and key cross-file contracts before backing up/writing.
    import ast
    ast.parse(new_app)
    required_app = (
        "class BatchMatchWorker(QObject):",
        "worker = BatchMatchWorker(self._batch_import_text, self._catalog_rows)",
        "def applyBatchImportResults(self):",
        "self.songs_source.set_selected_many(resolved_identities, True)",
        "self.songs_proxy.set_batch_filter(resolved_identities)",
        "def toggleShowSelected(self):",
        "def resetCatalogFilters(self):",
    )
    missing = [item for item in required_app if item not in new_app]
    if missing:
        raise SystemExit("App contract check failed: " + ", ".join(missing))
    if "CatalogScanner(" in new_app[new_app.find("class BatchMatchWorker"):new_app.find("class TJAPlaylisterBridge")]:
        raise SystemExit("Batch matching still appears to instantiate CatalogScanner; no files were changed.")
    if "BATCH RESULTS ·" not in new_qml or "SHOW SELECTED" not in new_qml or "RESET" not in new_qml:
        raise SystemExit("QML contract check failed; no files were changed.")
    if "NO PROBLEM ENTRIES" in new_qml:
        raise SystemExit("QML still contains the obsolete empty-review placeholder; no files were changed.")

    changed = [
        (app_path, new_app, app_bom, app_newline),
        (qml_path, new_qml, qml_bom, qml_newline),
    ]
    backups: list[Path] = []
    try:
        for path, content, has_bom, newline in changed:
            n = 0
            backup = path.with_name(path.name + ".bak.batch-catalog")
            while backup.exists():
                n += 1
                backup = path.with_name(path.name + f".bak.batch-catalog.{n:03d}")
            backup.write_bytes(path.read_bytes())
            backups.append(backup)
            _write_source(path, content, has_bom, newline)
    except Exception:
        # Restore any file already replaced if a later write fails.
        for backup in backups:
            original = backup.name.split(".bak.batch-catalog")[0]
            target = backup.with_name(original)
            target.write_bytes(backup.read_bytes())
        raise

    print("Batch catalog workflow applied.")
    print("Updated: tja_playlister_app.py, qml/Main.qml")
    print("Created backups: " + ", ".join(path.name for path in backups))
    print("Selections are preserved by RESET; batch matches are selected in the catalog only.")


if __name__ == "__main__":
    main()
