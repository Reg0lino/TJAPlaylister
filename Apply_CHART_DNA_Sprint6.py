#!/usr/bin/env python3
"""Install CHART DNA Sprint 6: scoped Pattern Finder and responsive UI."""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARKER = "SPRINT6_PATTERN_SCOPE_VERSION = 1"


class PatchError(RuntimeError):
    pass


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise PatchError(f"Expected one {label} marker, found {count}.")
    return source.replace(old, new, 1)


def replace_block(source: str, start: str, end: str, replacement: str, label: str) -> str:
    first = source.find(start)
    second = source.find(end, first + len(start)) if first >= 0 else -1
    if first < 0 or second < 0:
        raise PatchError(f"Could not locate the complete {label} block.")
    duplicate = source.find(start, first + len(start))
    if duplicate >= 0 and duplicate < second:
        raise PatchError(f"Ambiguous start marker for {label}.")
    return source[:first] + replacement + source[second:]


def patch_pattern_module(source: str) -> str:
    if MARKER in source:
        raise PatchError("Pattern scope support is already installed in tja_playlister_pattern_finder.py.")
    suffix = re.compile(r"def analyze_library_patterns\([\s\S]*?\n\n__all__ = \[[\s\S]*?\]\s*$")
    match = suffix.search(source)
    if not match:
        raise PatchError("Could not locate the Sprint 5 Pattern Finder wrapper.")
    replacement = '''SPRINT6_PATTERN_SCOPE_VERSION = 1


def resolve_pattern_scope_paths(
    catalog_rows: list[Mapping[str, Any]],
    playlist_rows: list[Mapping[str, Any]],
    scope: str,
) -> dict[str, Any]:
    """Resolve a deliberate Pattern Finder scope to physical TJA paths.

    Logical playlist/catalog tracks expand to physical TJA copies. Copies remain
    independent analysis records, while repeated physical paths are de-duplicated.
    """
    labels = {
        "playlist_selected": "Selected playlist tracks",
        "playlist_all": "Current playlist",
        "catalog_selected": "Selected catalog tracks",
        "library": "Entire library",
    }
    if scope not in labels:
        raise ValueError(f"Unknown Pattern Finder scope: {scope!r}")

    by_identity = {
        str(row.get("identity") or ""): row
        for row in catalog_rows
        if str(row.get("identity") or "")
    }
    if scope == "library":
        selected_rows = list(catalog_rows)
    elif scope == "catalog_selected":
        selected_rows = [row for row in catalog_rows if row.get("selected")]
    elif scope == "playlist_all":
        selected_rows = list(playlist_rows)
    else:
        selected_rows = [row for row in playlist_rows if row.get("selected")]

    paths: list[str] = []
    seen: set[str] = set()
    unavailable = 0
    logical_song_count = 0
    for selected in selected_rows:
        row: Mapping[str, Any] | None = selected
        if scope in {"playlist_selected", "playlist_all"}:
            identity = str(selected.get("identity") or "")
            row = by_identity.get(identity) if identity else None
            if row is None:
                unavailable += 1
                continue
        logical_song_count += 1
        raw_paths = row.get("paths") or [row.get("path")]
        for raw_path in raw_paths:
            if not raw_path:
                continue
            candidate = Path(str(raw_path)).expanduser()
            if candidate.suffix.casefold() != ".tja":
                continue
            key = os.path.normcase(os.path.abspath(str(candidate))).casefold()
            if key not in seen:
                seen.add(key)
                paths.append(str(candidate))

    paths.sort(key=str.casefold)
    return {
        "scope": scope,
        "scope_label": labels[scope],
        "logical_song_count": logical_song_count,
        "unavailable_song_count": unavailable,
        "paths": paths,
    }


def analyze_library_patterns(
    paths: Iterable[str | Path],
    songs_root: str | Path,
    analysis_dir: str | Path,
    analysis_iterator: Any,
    progress_callback: Any = None,
    *,
    persist_calibration: bool = True,
    scope_label: str = "Entire library",
    logical_song_count: int | None = None,
) -> dict[str, Any]:
    """Analyze a caller-selected scope and optionally persist library cut-offs.

    Focused scans calculate a temporary density profile for their own results,
    but never overwrite the installed library's calibration file. This keeps
    chart tags stable when a user examines a small selection or one playlist.
    """
    results = analysis_iterator(
        paths,
        songs_root,
        analysis_dir,
        progress_callback=progress_callback,
    )
    index = build_pattern_finder_index(results)
    index["summary"]["scope_label"] = str(scope_label)
    index["summary"]["logical_song_count"] = (
        int(logical_song_count) if logical_song_count is not None else None
    )
    index["density_calibration_persisted"] = bool(persist_calibration)
    if persist_calibration:
        calibration_path = save_density_calibration(
            analysis_dir, songs_root, index["density_calibration"]
        )
        index["density_calibration_file"] = calibration_path.name
    else:
        index["density_calibration_file"] = ""
    return index


__all__ = [
    "INDEX_SCHEMA_VERSION",
    "DENSITY_CALIBRATION_VERSION",
    "SPRINT6_PATTERN_SCOPE_VERSION",
    "build_pattern_finder_index",
    "calibrate_library_density",
    "save_density_calibration",
    "load_density_calibration",
    "resolve_pattern_scope_paths",
    "analyze_library_patterns",
]
'''
    return source[:match.start()] + replacement


def patch_app(source: str) -> str:
    if MARKER in source:
        raise PatchError("App-side Pattern Finder scope support is already installed.")
    source = replace_once(
        source,
        "from tja_playlister_pattern_finder import analyze_library_patterns",
        "from tja_playlister_pattern_finder import analyze_library_patterns, resolve_pattern_scope_paths\n# " + MARKER,
        "Pattern Finder import",
    )

    playlist_model = '''class PlaylistSongModel(QAbstractListModel):
    TitleRole = int(Qt.ItemDataRole.UserRole) + 1
    SubtitleRole = TitleRole + 1
    HashRole = TitleRole + 2
    IdentityRole = TitleRole + 3
    PathRole = TitleRole + 4
    AvailableRole = TitleRole + 5
    DuplicateCountRole = TitleRole + 6
    SelectedRole = TitleRole + 7

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.rows: list[dict] = []
        self._role_names = {
            self.TitleRole: b"title",
            self.SubtitleRole: b"subtitle",
            self.HashRole: b"hash",
            self.IdentityRole: b"identity",
            self.PathRole: b"path",
            self.AvailableRole: b"available",
            self.DuplicateCountRole: b"duplicateCount",
            self.SelectedRole: b"selected",
        }

    def roleNames(self):  # noqa: N802 - Qt API
        return self._role_names

    def rowCount(self, parent=QModelIndex()):  # noqa: N802 - Qt API
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index: QModelIndex, role: int = int(Qt.ItemDataRole.DisplayRole)):
        if not index.isValid() or not (0 <= index.row() < len(self.rows)):
            return None
        row = self.rows[index.row()]
        mapping = {
            self.TitleRole: "title",
            self.SubtitleRole: "subtitle",
            self.HashRole: "hash",
            self.IdentityRole: "identity",
            self.PathRole: "path",
            self.AvailableRole: "available",
            self.DuplicateCountRole: "duplicate_count",
            self.SelectedRole: "selected",
        }
        key = mapping.get(int(role))
        return row.get(key) if key else None

    def setRows(self, rows: list[dict]):  # noqa: N802 - Qt API
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def set_selected(self, row_index: int, selected: bool) -> bool:
        row_index = int(row_index)
        if not (0 <= row_index < len(self.rows)):
            return False
        row = self.rows[row_index]
        selected = bool(selected) and bool(row.get("available"))
        if bool(row.get("selected")) == selected:
            return False
        row["selected"] = selected
        index = self.index(row_index, 0)
        self.dataChanged.emit(index, index, [self.SelectedRole])
        return True

    def set_all_selected(self, selected: bool) -> int:
        changed = 0
        for row in self.rows:
            wanted = bool(selected) and bool(row.get("available"))
            if bool(row.get("selected")) == wanted:
                continue
            row["selected"] = wanted
            changed += 1
        if changed and self.rows:
            self.dataChanged.emit(
                self.index(0, 0), self.index(len(self.rows) - 1, 0), [self.SelectedRole]
            )
        return changed

    @property
    def selected_count(self) -> int:
        return sum(bool(row.get("selected")) for row in self.rows)

    def move_row(self, source_index: int, target_index: int) -> bool:
        count = len(self.rows)
        source_index = int(source_index)
        target_index = int(target_index)
        if not (0 <= source_index < count and 0 <= target_index < count):
            return False
        if source_index == target_index:
            return False
        # Qt's destinationChild is expressed before the source row is removed.
        destination_child = target_index if target_index < source_index else target_index + 1
        if not self.beginMoveRows(QModelIndex(), source_index, source_index, QModelIndex(), destination_child):
            return False
        move_list_item(self.rows, source_index, target_index)
        self.endMoveRows()
        return True


'''
    source = replace_block(
        source,
        "class PlaylistSongModel(QAbstractListModel):\n",
        "class BatchReviewModel(QAbstractListModel):\n",
        playlist_model,
        "PlaylistSongModel",
    )

    worker = '''class PatternFinderWorker(QObject):
    finished = Signal(dict)
    failed = Signal(str)
    progress = Signal(int, int, str)

    def __init__(
        self,
        paths: list[str],
        songs_root: Path,
        analysis_dir: Path,
        scope_label: str,
        persist_calibration: bool,
        logical_song_count: int,
    ):
        super().__init__()
        self.paths = list(paths)
        self.songs_root = Path(songs_root)
        self.analysis_dir = Path(analysis_dir)
        self.scope_label = str(scope_label)
        self.persist_calibration = bool(persist_calibration)
        self.logical_song_count = int(logical_song_count)

    @Slot()
    def run(self):
        try:
            result = analyze_library_patterns(
                self.paths,
                self.songs_root,
                self.analysis_dir,
                iter_analyzed_chart_paths,
                progress_callback=self.progress.emit,
                persist_calibration=self.persist_calibration,
                scope_label=self.scope_label,
                logical_song_count=self.logical_song_count,
            )
            self.finished.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))


'''
    source = replace_block(
        source,
        "class PatternFinderWorker(QObject):\n",
        "class TJAPlaylisterBridge(QObject):\n",
        worker,
        "PatternFinderWorker",
    )
    source = replace_once(source, "    playlistChanged = Signal()\n", "    playlistChanged = Signal()\n    playlistSelectionChanged = Signal()\n", "playlist selection signal")
    source = replace_once(
        source,
        "        self._pattern_finder_progress_total = 0\n",
        "        self._pattern_finder_progress_total = 0\n        self._pattern_finder_scope_label = \"No scope selected\"\n",
        "Pattern Finder scope state",
    )
    source = replace_once(
        source,
        '''    @Property(int, notify=selectionChanged)
    def selectedCount(self) -> int:  # noqa: N802 - QML API
        return self._selected_count
''',
        '''    @Property(int, notify=selectionChanged)
    def selectedCount(self) -> int:  # noqa: N802 - QML API
        return self._selected_count

    @Property(int, notify=playlistSelectionChanged)
    def playlistSelectedCount(self) -> int:  # noqa: N802 - QML API
        return self.playlist_model.selected_count
''',
        "playlist selection count property",
    )

    sync_block = '''    def _sync_playlist_model(self) -> None:
        catalog = self._catalog_identity_map()
        selected_identities = {
            str(row.get("identity") or "")
            for row in self._playlist_rows
            if row.get("selected") and row.get("identity")
        }
        rows = []
        for entry in self._current_entries:
            key = (entry["hash"], entry["title"], entry["subtitle"])
            song = catalog.get(key)
            identity = song.get("identity") if song else ""
            rows.append({
                "hash": entry["hash"],
                "title": entry["title"],
                "subtitle": entry["subtitle"],
                "identity": identity,
                "path": song.get("path") if song else "",
                "wave": song.get("wave", "") if song else "",
                "available": bool(song),
                "duplicate_count": song.get("duplicate_count", 1) if song else 0,
                "selected": bool(identity and identity in selected_identities),
            })
        # Keep one shared row list: PlaylistSongModel.move_row() mutates this
        # same object, so _playlist_rows must never be moved independently.
        self._playlist_rows = rows
        self.playlist_model.setRows(rows)
        self.playlistSelectionChanged.emit()

    def _set_playlist_song_selected(self, index: int, selected: bool) -> None:
        if self.playlist_model.set_selected(index, selected):
            self.playlistSelectionChanged.emit()

    @Slot(int, bool)
    def setPlaylistSongSelected(self, index: int, selected: bool):  # noqa: N802 - QML API
        self._set_playlist_song_selected(index, selected)

    @Slot()
    def selectAllPlaylistSongs(self):  # noqa: N802 - QML API
        self.playlist_model.set_all_selected(True)
        self.playlistSelectionChanged.emit()
        self._set_status(f"Selected {self.playlist_model.selected_count:,} available playlist track(s).")

    @Slot()
    def clearPlaylistSongSelection(self):  # noqa: N802 - QML API
        self.playlist_model.set_all_selected(False)
        self.playlistSelectionChanged.emit()

'''
    source = replace_block(
        source,
        "    def _sync_playlist_model(self) -> None:\n",
        "    def _update_filter_options(self, result: dict) -> None:\n",
        sync_block,
        "playlist model synchronization and selection methods",
    )
    source = replace_once(
        source,
        "        self._dirty = False\n        self.dirtyChanged.emit()\n        self._sync_playlist_model()\n\n    def _catalog_identity_map",
        "        self._dirty = False\n        self.dirtyChanged.emit()\n        self._playlist_rows = []  # Selection belongs to the playlist currently being edited.\n        self._sync_playlist_model()\n\n    def _catalog_identity_map",
        "clear playlist track selection when switching playlists",
    )

    run_block = '''    @Slot(str)
    def runPatternFinder(self, scope: str):  # noqa: N802 - QML API
        if self._pattern_finder_busy or self._chart_analysis_busy:
            self._set_status("A CHART DNA analysis is already running.")
            return
        if self._busy:
            self._set_status("Wait for the Songs catalog scan to finish before running Pattern Finder.")
            return
        if not self._songs_root.is_dir():
            self._warn("SONGS FOLDER NOT FOUND", f"The configured Songs folder does not exist: {self._songs_root}")
            return

        try:
            selection = resolve_pattern_scope_paths(
                self._catalog_rows,
                self._playlist_rows,
                str(scope or ""),
            )
        except ValueError as exc:
            self._warn("INVALID PATTERN FINDER SCOPE", str(exc))
            return
        paths = list(selection["paths"])
        if not paths:
            label = selection.get("scope_label") or "Selected scope"
            unavailable = int(selection.get("unavailable_song_count") or 0)
            suffix = f" {unavailable:,} playlist track(s) are unavailable." if unavailable else ""
            self._warn(
                "NO CHARTS IN SELECTED SCOPE",
                f"{label} contains no available physical TJA files.{suffix} Select playlist tracks, choose a populated playlist, or explicitly choose the entire library.",
            )
            return

        scope_label = str(selection["scope_label"])
        persist_calibration = str(scope) == "library"
        logical_song_count = int(selection["logical_song_count"])
        self._pattern_finder_scope_label = scope_label
        self._pattern_finder_busy = True
        self._pattern_finder_json = "{}"
        self._pattern_finder_error = ""
        self._pattern_finder_progress = 0
        self._pattern_finder_progress_total = len(paths)
        self._pattern_finder_status = (
            f"Preparing {scope_label.lower()} analysis for {len(paths):,} physical TJA file(s)…"
        )
        self.patternFinderChanged.emit()

        thread = QThread(self)
        worker = PatternFinderWorker(
            paths,
            self._songs_root,
            Path(__file__).resolve().parent / "tja_analysis",
            scope_label,
            persist_calibration,
            logical_song_count,
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_pattern_finder_progress)
        worker.finished.connect(self._on_pattern_finder_finished)
        worker.failed.connect(self._on_pattern_finder_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_pattern_finder_thread_finished)
        self._pattern_finder_thread = thread
        self._pattern_finder_worker = worker
        thread.start()

    @Slot()
    def analyzeEntireLibrary(self):  # noqa: N802 - compatibility with earlier QML callers
        self.runPatternFinder("library")

'''
    source = replace_block(
        source,
        "    @Slot()\n    def analyzeEntireLibrary(self):",
        "    @Slot(int, int, str)\n    def _on_pattern_finder_progress",
        run_block,
        "Pattern Finder scope runner",
    )
    source = replace_once(
        source,
        '        self._pattern_finder_status = f"Analyzing library {current:,} of {total:,}: {Path(source_path).name}"\n',
        '        self._pattern_finder_status = f"Analyzing {self._pattern_finder_scope_label.lower()} {current:,} of {total:,}: {Path(source_path).name}"\n',
        "scoped Pattern Finder progress text",
    )

    finished_start = "    @Slot(dict)\n    def _on_pattern_finder_finished(self, result: dict) -> None:\n"
    finished_end = "    @Slot(str)\n    def _on_pattern_finder_failed(self, message: str) -> None:\n"
    finished_block = '''    @Slot(dict)
    def _on_pattern_finder_finished(self, result: dict) -> None:
        self._pattern_finder_json = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        self._pattern_finder_busy = False
        summary = result.get("summary") or {}
        analyzed = int(summary.get("analyzed_files") or 0)
        errors = int(summary.get("error_files") or 0)
        calibration = result.get("density_calibration") or {}
        persisted = bool(result.get("density_calibration_persisted"))
        density_status = (
            f"Density bands at {calibration.get('low_upper_nps'):.2f} / {calibration.get('medium_upper_nps'):.2f} NPS"
            if calibration.get("enabled") else "Density profile unavailable: " + str(calibration.get("reason") or "insufficient samples")
        )
        if not persisted:
            density_status += " (scope preview only; saved library cut-offs unchanged)"
        self._pattern_finder_status = (
            f"{summary.get('scope_label') or self._pattern_finder_scope_label}: "
            f"{analyzed:,} physical chart(s) indexed; {summary.get('pattern_count', 0):,} pattern signatures; "
            f"{errors:,} error(s). {density_status}."
        )
        self.patternFinderChanged.emit()
        self._set_status(
            f"{self._pattern_finder_scope_label} Pattern Finder ready."
            if not errors else f"{self._pattern_finder_scope_label} Pattern Finder completed with file errors."
        )

'''
    source = replace_block(source, finished_start, finished_end, finished_block, "Pattern Finder completion handler")
    source = replace_once(
        source,
        '        self._pattern_finder_status = "Whole-library analysis failed."\n',
        '        self._pattern_finder_status = f"{self._pattern_finder_scope_label} analysis failed."\n',
        "scoped Pattern Finder failure text",
    )
    return source


def patch_qml(source: str) -> str:
    if MARKER in source:
        raise PatchError("QML Pattern Finder scope support is already installed.")

    source = replace_once(source, '        title: "PATTERN FINDER · FULL LIBRARY"\n', '        title: "PATTERN FINDER"\n', "Pattern Finder dialog title")
    source = replace_once(
        source,
        "        width: Math.min(1160, window.width - 44)\n        height: Math.min(830, window.height - 44)\n",
        "        width: Math.min(1050, window.width - 36)\n        height: Math.min(660, window.height - 64)\n        padding: 8\n",
        "responsive Pattern Finder dialog dimensions",
    )
    source = replace_once(
        source,
        '        property int kindIndex: 0\n\n        function patternKey(item) {',
        '        property int kindIndex: 0\n        property int scopeIndex: 0\n\n        function scopeCode() {\n            return ["playlist_selected", "playlist_all", "catalog_selected", "library"][scopeIndex] || "playlist_selected"\n        }\n\n        function chooseDefaultScope() {\n            if (bridge.playlistSelectedCount > 0)\n                scopeIndex = 0\n            else if (playlistList.count > 0)\n                scopeIndex = 1\n            else if (bridge.selectedCount > 0)\n                scopeIndex = 2\n            else\n                scopeIndex = 0\n        }\n\n        function scopeHasTracks() {\n            if (scopeIndex === 0) return bridge.playlistSelectedCount > 0\n            if (scopeIndex === 1) return playlistList.count > 0\n            if (scopeIndex === 2) return bridge.selectedCount > 0\n            return bridge.songCount > 0\n        }\n\n        function patternKey(item) {',
        "Pattern Finder scope helpers",
    )
    source = replace_once(
        source,
        '''        contentItem: ColumnLayout {
            anchors.fill: parent
            spacing: 9
''',
        '''        contentItem: ScrollView {
            id: patternFinderScroll
            anchors.fill: parent
            clip: true
            contentWidth: availableWidth
            ScrollBar.vertical.policy: ScrollBar.AsNeeded

            ColumnLayout {
                width: patternFinderScroll.availableWidth
                spacing: 9
''',
        "Pattern Finder scroll container",
    )
    source = replace_once(
        source,
        '''                FlatButton {
                    text: bridge.patternFinderBusy ? "ANALYZING…" : "ANALYZE LIBRARY"
                    accent: window.taikoYellow
                    enabled: !bridge.patternFinderBusy && !bridge.chartAnalysisBusy && !bridge.isBusy
                    ToolTip.text: "Analyze every physical TJA file in the current Songs catalog; unchanged charts reuse their cached JSON"
                    onClicked: bridge.analyzeEntireLibrary()
                }
''',
        '''                FlatButton {
                    text: bridge.patternFinderBusy ? "ANALYZING…" : (patternFinderDialog.scopeIndex === 3 ? "ANALYZE FULL LIBRARY" : "RUN FOCUSED ANALYSIS")
                    accent: window.taikoYellow
                    enabled: !bridge.patternFinderBusy && !bridge.chartAnalysisBusy && !bridge.isBusy && patternFinderDialog.scopeHasTracks()
                    ToolTip.text: "Analyze only the selected scope. Full-library analysis is an explicit choice; unchanged files reuse their cached JSON."
                    onClicked: bridge.runPatternFinder(patternFinderDialog.scopeCode())
                }
''',
        "scoped Pattern Finder run button",
    )
    scope_row = '''
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Text { text: "SCAN SCOPE"; color: window.taikoYellow; font.bold: true; font.pixelSize: 10 }
                ComboBox {
                    id: patternScopeCombo
                    Layout.fillWidth: true
                    model: [
                        "SELECTED PLAYLIST TRACKS · " + bridge.playlistSelectedCount,
                        "CURRENT PLAYLIST · " + playlistList.count,
                        "SELECTED CATALOG TRACKS · " + bridge.selectedCount,
                        "ENTIRE LIBRARY · " + bridge.songCount
                    ]
                    currentIndex: patternFinderDialog.scopeIndex
                    enabled: !bridge.patternFinderBusy
                    onActivated: function(index) { patternFinderDialog.scopeIndex = index }
                }
                Text {
                    text: patternFinderDialog.scopeIndex === 3 ? "Full scan" : "Focused scan"
                    color: patternFinderDialog.scopeIndex === 3 ? window.taikoRed : window.blue
                    font.pixelSize: 9
                    font.bold: true
                }
            }
'''
    source = replace_once(
        source,
        '''            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 4
                color: "#202020"
''',
        scope_row + '''
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 4
                color: "#202020"
''',
        "Pattern Finder scan scope selector",
    )
    source = replace_once(
        source,
        '''            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 10

                Rectangle {
                    Layout.preferredWidth: 315
''',
        '''            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(360, Math.max(240, window.height * 0.43))
                Layout.minimumHeight: 240
                spacing: 10

                Rectangle {
                    Layout.preferredWidth: 315
''',
        "Pattern Finder results panel sizing",
    )
    source = replace_once(
        source,
        '            text: bridge.patternFinderBusy ? "Building the pattern index…" : "No signatures match this filter. Run ANALYZE LIBRARY first."\n',
        '            text: bridge.patternFinderBusy ? "Building the pattern index…" : "No signatures match this filter. Choose a scan scope and run analysis."\n',
        "Pattern Finder empty-state text",
    )
    source = replace_once(
        source,
        '''                    const density = calibration.enabled
                        ? "DENSITY CUT-OFFS  LOW ≤ " + calibration.low_upper_nps + " NPS  ·  MEDIUM ≤ " + calibration.medium_upper_nps + " NPS  ·  HIGH ABOVE"
                        : "DENSITY BANDS INACTIVE  ·  " + (calibration.reason || "Run whole-library analysis to calibrate the installed chart collection.")
                    return summary.chart_files
                        ? Number(summary.analyzed_files || 0).toLocaleString(Qt.locale(), 'f', 0) + " / " + Number(summary.chart_files || 0).toLocaleString(Qt.locale(), 'f', 0)
                          + " physical files analyzed  ·  " + Number(summary.course_count || 0).toLocaleString(Qt.locale(), 'f', 0) + " courses  ·  " + density
                        : density
''',
        '''                    const persisted = patternFinderDialog.indexData.density_calibration_persisted === true
                    const density = calibration.enabled
                        ? (persisted ? "LIBRARY CUT-OFFS  LOW ≤ " : "SCOPE PREVIEW ONLY  LOW ≤ ") + calibration.low_upper_nps
                          + " NPS  ·  MEDIUM ≤ " + calibration.medium_upper_nps + " NPS  ·  HIGH ABOVE"
                        : "DENSITY BANDS INACTIVE  ·  " + (calibration.reason || "Not enough distinct density samples.")
                    return summary.chart_files
                        ? (summary.scope_label || "Selected scope") + "  ·  "
                          + Number(summary.logical_song_count || 0).toLocaleString(Qt.locale(), 'f', 0) + " logical track(s)  ·  "
                          + Number(summary.analyzed_files || 0).toLocaleString(Qt.locale(), 'f', 0) + " / " + Number(summary.chart_files || 0).toLocaleString(Qt.locale(), 'f', 0)
                          + " physical files analyzed  ·  " + Number(summary.course_count || 0).toLocaleString(Qt.locale(), 'f', 0) + " courses  ·  " + density
                        : "Choose a scan scope. The full library is never scanned unless you explicitly choose it."
''',
        "scoped Pattern Finder summary",
    )
    source = replace_once(
        source,
        '                    text: "Analysis is read-only. Every physical TJA copy remains a separate result; complete occurrence lists stay in the per-chart cache."\n',
        '                    text: "Only the chosen scope is analyzed. Playlist/catalog selections do not change playlist order; focused density profiles never overwrite saved library cut-offs."\n',
        "Pattern Finder scope footer note",
    )
    source = replace_once(
        source,
        '''            }
        }
        onOpened: refreshData()
    }

    Dialog {
        id: chartAnalysisDialog
''',
        '''            }
            }
        }
        onOpened: { chooseDefaultScope(); refreshData() }
    }

    Dialog {
        id: chartAnalysisDialog
''',
        "Pattern Finder ScrollView closing and scope initialization",
    )

    source = replace_once(
        source,
        '''                        Rectangle {
                            id: playlistFrame
''',
        '''                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            Text {
                                Layout.fillWidth: true
                                text: bridge.playlistSelectedCount.toLocaleString(Qt.locale(), 'f', 0) + " SELECTED · PATTERN SCAN"
                                color: window.taikoYellow
                                font.pixelSize: 9
                                font.bold: true
                            }
                            FlatButton { text: "SELECT ALL"; accent: window.taikoYellow; quiet: true; enabled: playlistList.count > 0; onClicked: bridge.selectAllPlaylistSongs() }
                            FlatButton { text: "CLEAR"; accent: window.line; quiet: true; enabled: bridge.playlistSelectedCount > 0; onClicked: bridge.clearPlaylistSongSelection() }
                            FlatButton { text: "PATTERN FINDER"; accent: window.blue; enabled: playlistList.count > 0 || bridge.selectedCount > 0; onClicked: patternFinderDialog.open() }
                        }

                        Rectangle {
                            id: playlistFrame
''',
        "playlist pattern selection toolbar",
    )
    source = replace_once(
        source,
        '''                                                ToolTip.visible: containsMouse
                                            }
                                        }
                                        Text { text: (index + 1).toString().padStart(2, "0"); color: window.taikoRed; font.pixelSize: Math.round(11 * window.baseFontScale); font.bold: true; Layout.preferredWidth: 24 }
''',
        '''                                                ToolTip.visible: containsMouse
                                            }
                                        }
                                        Rectangle {
                                            Layout.preferredWidth: 22
                                            Layout.preferredHeight: 22
                                            color: model.selected ? "#3B3020" : "#101010"
                                            border.color: model.selected ? window.taikoYellow : window.line
                                            border.width: 1
                                            Text { anchors.centerIn: parent; text: model.selected ? "✓" : ""; color: window.taikoYellow; font.pixelSize: 14; font.bold: true }
                                            TapHandler {
                                                acceptedButtons: Qt.LeftButton
                                                onTapped: bridge.setPlaylistSongSelected(index, !model.selected)
                                            }
                                            ToolTip.text: "Select this playlist track for a focused Pattern Finder scan"
                                        }
                                        Text { text: (index + 1).toString().padStart(2, "0"); color: window.taikoRed; font.pixelSize: Math.round(11 * window.baseFontScale); font.bold: true; Layout.preferredWidth: 24 }
''',
        "playlist track selection toggle",
    )
    source = source.replace(
        '    Dialog {\n        id: patternFinderDialog\n',
        '    // ' + MARKER + '\n    Dialog {\n        id: patternFinderDialog\n',
        1,
    )
    return source


def patch_legacy_ui_test(source: str) -> str:
    source = replace_once(
        source,
        '        self.assertIn("onClicked: bridge.analyzeEntireLibrary()", self.qml)\n',
        '        self.assertIn("onClicked: bridge.runPatternFinder(patternFinderDialog.scopeCode())", self.qml)\n',
        "legacy Pattern Finder UI assertion",
    )
    return replace_once(
        source,
        '        self.assertIn("def analyzeEntireLibrary(self)", self.app)\n',
        '        self.assertIn("def runPatternFinder(self, scope: str)", self.app)\n',
        "legacy Pattern Finder bridge assertion",
    )


def write_atomic(path: Path, content: str) -> None:
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n",
            prefix=f".{path.name}.", suffix=".tmp", dir=path.parent, delete=False,
        ) as stream:
            temp_path = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, path)
        temp_path = None
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def main() -> int:
    targets = {
        "tja_playlister_pattern_finder.py": patch_pattern_module,
        "tja_playlister_app.py": patch_app,
        "qml/Main.qml": patch_qml,
        "tests/test_tja_playlister_pattern_finder_ui_contract.py": patch_legacy_ui_test,
    }
    updates: dict[Path, str] = {}
    for relative, transform in targets.items():
        path = ROOT / relative
        if not path.is_file():
            raise PatchError(f"Required project file not found: {relative}")
        updates[path] = transform(path.read_text(encoding="utf-8"))
    for path, content in updates.items():
        write_atomic(path, content)
    print("CHART DNA Sprint 6 installed.")
    print("Playlist tracks can now be selected independently for focused Pattern Finder scans.")
    print("Scopes: selected playlist tracks, current playlist, selected catalog tracks, entire library.")
    print("The dialog is constrained and scrollable; focused scans do not overwrite library density calibration.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PatchError as exc:
        print(f"PATCH ABORTED: {exc}")
        raise SystemExit(3)
