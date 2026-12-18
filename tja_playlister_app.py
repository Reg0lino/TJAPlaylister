#!/usr/bin/env python3
"""PySide6/QML bridge for TJAPlaylister."""
from __future__ import annotations

import json
import os
import shutil
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QAbstractListModel,
    QModelIndex,
    QObject,
    Property,
    QSortFilterProxyModel,
    QThread,
    Qt,
    Signal,
    Slot,
    QUrl,
)
from PySide6.QtGui import QDesktopServices

from tja_playlister_catalog import CatalogScanner, DEFAULT_SONGS_ROOT
from tja_playlister_chart_dna import analyze_chart_paths, iter_analyzed_chart_paths
from tja_playlister_pattern_finder import analyze_library_patterns, resolve_pattern_scope_paths
from tja_playlister_pattern_actions import append_pattern_match_songs, resolve_pattern_playlist_rows
# SPRINT7_PATTERN_PLAYLIST_ACTIONS_VERSION = 1
# SPRINT6_PATTERN_SCOPE_VERSION = 1
from tja_playlister_batch import match_batch_titles, parse_batch_titles
from tja_playlister_logic import (
    CATEGORY_OPTIONS, OTHER_CATEGORY, catalog_sort_key, move_list_item, normalize_search_query,
    sort_playlist_entries,
)
from tja_playlister_audio import resolve_chart_audio
from tja_playlister_integrity import (
    load_playlists_from_songs,
    path_key,
    read_text_file,
    validate_playlist_name,
    write_playlist_for_songs,
)


class SongListModel(QAbstractListModel):
    TitleRole = int(Qt.ItemDataRole.UserRole) + 1
    SubtitleRole = TitleRole + 1
    GenreRole = TitleRole + 2
    HashRole = TitleRole + 3
    PathRole = TitleRole + 4
    IdentityRole = TitleRole + 5
    PlaylistableRole = TitleRole + 6
    DuplicateCountRole = TitleRole + 7
    LastModifiedRole = TitleRole + 8
    LastModifiedTextRole = TitleRole + 9
    EseLabelsRole = TitleRole + 10
    EsePlatformsRole = TitleRole + 11
    EseVersionsRole = TitleRole + 12
    EseCategoriesRole = TitleRole + 13
    SelectedRole = TitleRole + 14
    LevelsRole = TitleRole + 15
    SearchTextRole = TitleRole + 16
    CategoryRole = TitleRole + 17
    CategoriesRole = TitleRole + 18
    SongFolderRole = TitleRole + 19
    SongFoldersRole = TitleRole + 20

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.rows: list[dict] = []
        self._role_names = {
            self.TitleRole: b"title",
            self.SubtitleRole: b"subtitle",
            self.GenreRole: b"genre",
            self.HashRole: b"hash",
            self.PathRole: b"path",
            self.IdentityRole: b"identity",
            self.PlaylistableRole: b"playlistable",
            self.DuplicateCountRole: b"duplicateCount",
            self.LastModifiedRole: b"lastModified",
            self.LastModifiedTextRole: b"lastModifiedText",
            self.EseLabelsRole: b"eseLabels",
            self.EsePlatformsRole: b"esePlatforms",
            self.EseVersionsRole: b"eseVersions",
            self.EseCategoriesRole: b"eseCategories",
            self.SelectedRole: b"selected",
            self.LevelsRole: b"levels",
            self.SearchTextRole: b"searchText",
            self.CategoryRole: b"category",
            self.CategoriesRole: b"categories",
            self.SongFolderRole: b"songFolder",
            self.SongFoldersRole: b"songFolders",
        }
        self._identity_to_row: dict[str, int] = {}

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
            self.GenreRole: "genre",
            self.HashRole: "hash",
            self.PathRole: "path",
            self.IdentityRole: "identity",
            self.PlaylistableRole: "playlistable",
            self.DuplicateCountRole: "duplicate_count",
            self.LastModifiedRole: "last_modified",
            self.LastModifiedTextRole: "last_modified_text",
            self.EseLabelsRole: "ese_labels",
            self.EsePlatformsRole: "ese_platforms",
            self.EseVersionsRole: "ese_versions",
            self.EseCategoriesRole: "ese_categories",
            self.SelectedRole: "selected",
            self.LevelsRole: "levels",
            self.SearchTextRole: "search_text",
            self.CategoryRole: "category",
            self.CategoriesRole: "categories",
            self.SongFolderRole: "song_folder",
            self.SongFoldersRole: "song_folders",
        }
        key = mapping.get(int(role))
        return row.get(key) if key else None

    def setRows(self, rows: list[dict]):  # noqa: N802 - Qt API
        self.beginResetModel()
        self.rows = rows
        self._identity_to_row = {row["identity"]: i for i, row in enumerate(rows)}
        self.endResetModel()

    def set_selected(self, identity: str, selected: bool) -> None:
        row_number = self._identity_to_row.get(identity)
        if row_number is None:
            return
        row = self.rows[row_number]
        if bool(row.get("selected")) == bool(selected):
            return
        row["selected"] = bool(selected)
        index = self.index(row_number, 0)
        self.dataChanged.emit(index, index, [self.SelectedRole])

    def clear_selected(self) -> None:
        changed = []
        for index, row in enumerate(self.rows):
            if row.get("selected"):
                row["selected"] = False
                changed.append(index)
        if changed:
            self.dataChanged.emit(
                self.index(min(changed), 0), self.index(max(changed), 0), [self.SelectedRole]
            )

    def set_selected_many(self, identities: list[str], selected: bool) -> int:
        changed: list[int] = []
        for identity in identities:
            row_number = self._identity_to_row.get(identity)
            if row_number is None:
                continue
            row = self.rows[row_number]
            if bool(row.get("selected")) != bool(selected):
                row["selected"] = bool(selected)
                changed.append(row_number)
        if changed:
            self.dataChanged.emit(
                self.index(min(changed), 0), self.index(max(changed), 0), [self.SelectedRole]
            )
        return len(changed)

    def row_for_identity(self, identity: str) -> dict | None:
        index = self._identity_to_row.get(identity)
        return self.rows[index] if index is not None else None


class PlaylistSongModel(QAbstractListModel):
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


class BatchReviewModel(QAbstractListModel):
    """Flat review list: query headers, candidate checkboxes and no-match notes."""
    _FIELDS = (
        "kind", "query", "status", "message", "title", "tja_title", "subtitle", "folder",
        "file_details", "comment", "category", "genre", "match_label", "match_score",
        "selected", "selectable", "already_added", "hash", "identity", "duplicate_count",
    )
    _ROLE_IDS = dict(zip(_FIELDS, range(int(Qt.ItemDataRole.UserRole) + 1, int(Qt.ItemDataRole.UserRole) + len(_FIELDS) + 1)))

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.rows: list[dict[str, Any]] = []
        self._role_names = {role: name.encode("utf-8") for name, role in self._ROLE_IDS.items()}

    def roleNames(self):  # noqa: N802 - Qt API
        return self._role_names

    def rowCount(self, parent=QModelIndex()):  # noqa: N802 - Qt API
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index: QModelIndex, role: int = int(Qt.ItemDataRole.DisplayRole)):
        if not index.isValid() or not (0 <= index.row() < len(self.rows)):
            return None
        field = next((name for name, role_id in self._ROLE_IDS.items() if role_id == int(role)), None)
        return self.rows[index.row()].get(field) if field else None

    def setRows(self, rows: list[dict]):  # noqa: N802 - Qt API
        defaults = {
            "kind": "", "query": "", "status": "", "message": "", "title": "",
            "tja_title": "", "subtitle": "", "folder": "", "file_details": "", "comment": "",
            "category": "", "genre": "", "match_label": "", "match_score": 0,
            "selected": False, "selectable": False, "already_added": False,
            "hash": "", "identity": "", "duplicate_count": 1,
        }
        self.beginResetModel()
        self.rows = [{**defaults, **row} for row in rows]
        self.endResetModel()

    @property
    def selected_count(self) -> int:
        return sum(bool(row.get("selected")) for row in self.rows if row.get("kind") == "candidate")

    def set_selected(self, row_index: int, selected: bool) -> bool:
        if not (0 <= int(row_index) < len(self.rows)):
            return False
        row = self.rows[int(row_index)]
        if row.get("kind") != "candidate" or not row.get("selectable"):
            return False
        selected = bool(selected)
        if bool(row.get("selected")) == selected:
            return False
        row["selected"] = selected
        index = self.index(int(row_index), 0)
        self.dataChanged.emit(index, index, [self._ROLE_IDS["selected"]])
        return True


class SongFilterProxy(QSortFilterProxyModel):
    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.query = ""
        self.platform = "All platforms"
        self.version = "All versions"
        self.category = "All categories"
        self.sort_key = "title"
        self.batch_active = False
        self.batch_identities: set[str] = set()
        self.show_selected = False
        self.setDynamicSortFilter(True)
        self.sort(0, Qt.SortOrder.AscendingOrder)

    def set_batch_filter(self, identities: list[str] | set[str]) -> None:
        self.batch_identities = {str(x) for x in identities if x}
        self.batch_active = True
        self.invalidateFilter()

    def clear_batch_filter(self) -> bool:
        if not self.batch_active and not self.batch_identities:
            return False
        self.batch_active = False
        self.batch_identities = set()
        self.invalidateFilter()
        return True

    def set_show_selected(self, enabled: bool) -> bool:
        enabled = bool(enabled)
        if enabled == self.show_selected:
            return False
        self.show_selected = enabled
        self.invalidateFilter()
        return True

    def set_search(self, value: str) -> None:
        value = normalize_search_query(value, minimum_characters=3)
        if value != self.query:
            self.query = value
            self.invalidateFilter()

    def set_platform(self, value: str) -> None:
        value = str(value or "All platforms")
        if value != self.platform:
            self.platform = value
            self.invalidateFilter()

    def set_version(self, value: str) -> None:
        value = str(value or "All versions")
        if value != self.version:
            self.version = value
            self.invalidateFilter()

    def set_category(self, value: str) -> None:
        value = str(value or "All categories")
        if value != self.category:
            self.category = value
            self.invalidateFilter()

    def set_sort_key(self, value: str) -> None:
        value = str(value or "title").casefold()
        if value == self.sort_key:
            return
        self.sort_key = value
        # QSortFilterProxyModel may keep the existing order when sort() is
        # called again with the same column/direction. Unsort first so the
        # comparator is guaranteed to be evaluated using the new key.
        self.sort(-1, Qt.SortOrder.AscendingOrder)
        self.sort(0, Qt.SortOrder.AscendingOrder)

    @staticmethod
    def _fuzzy_token_match(token: str, haystack: str) -> bool:
        if token in haystack:
            return True
        if len(token) < 4:
            return False
        best = 0.0
        for word in haystack.split():
            if abs(len(word) - len(token)) > max(2, len(token) // 2):
                continue
            best = max(best, SequenceMatcher(None, token, word).ratio())
            if best >= 0.77:
                return True
        return False

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex):  # noqa: N802 - Qt API
        model = self.sourceModel()
        if model is None or source_row >= len(model.rows):
            return False
        row = model.rows[source_row]
        # Show-selected is a temporary view: it overrides all filters but
        # leaves the stored selection and the underlying filter values intact.
        if self.show_selected:
            return bool(row.get("selected"))
        if self.batch_active and str(row.get("identity") or "") not in self.batch_identities:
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
    
    @staticmethod
    def _difficulty_sort_value(row: dict) -> int:
        values = []
        for value in str(row.get("levels") or "").split(","):
            try:
                level = int(value.strip())
            except ValueError:
                continue
            if level >= 0:
                values.append(level)
        return max(values) if values else -1

    def lessThan(self, left: QModelIndex, right: QModelIndex):  # noqa: N802 - Qt API
        model = self.sourceModel()
        if model is None or not (0 <= left.row() < len(model.rows) and 0 <= right.row() < len(model.rows)):
            return super().lessThan(left, right)
        return catalog_sort_key(model.rows[left.row()], self.sort_key) < catalog_sort_key(
            model.rows[right.row()], self.sort_key
        )



class ScanWorker(QObject):
    finished = Signal(dict)
    failed = Signal(str)

    def __init__(self, songs_root: Path, cache_db: Path):
        super().__init__()
        self.songs_root = songs_root
        self.cache_db = cache_db

    @Slot()
    def run(self):
        try:
            result = CatalogScanner(self.songs_root, self.cache_db).scan()
            self.finished.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))


class BatchMatchWorker(QObject):
    # Match against the already-indexed catalog snapshot away from the UI thread.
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


class ChartAnalysisWorker(QObject):
    finished = Signal(list)
    failed = Signal(str)
    progress = Signal(int, int, str)

    def __init__(self, paths: list[str], songs_root: Path, analysis_dir: Path):
        super().__init__()
        self.paths = list(paths)
        self.songs_root = Path(songs_root)
        self.analysis_dir = Path(analysis_dir)

    @Slot()
    def run(self):
        try:
            results = analyze_chart_paths(
                self.paths,
                self.songs_root,
                self.analysis_dir,
                progress_callback=self.progress.emit,
            )
            self.finished.emit(results)
        except Exception as exc:
            self.failed.emit(str(exc))


class PatternFinderWorker(QObject):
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


class TJAPlaylisterBridge(QObject):
    statusChanged = Signal()
    warningRequested = Signal(str, str)
    songsRootChanged = Signal()
    songCountChanged = Signal()
    playlistNamesChanged = Signal()
    playlistChanged = Signal()
    playlistSelectionChanged = Signal()
    playlistArrangeChanged = Signal()
    busyChanged = Signal()
    filtersChanged = Signal()
    summaryChanged = Signal()
    selectionChanged = Signal()
    visibleCountChanged = Signal()
    dirtyChanged = Signal()
    uiZoomChanged = Signal()
    audioCandidatesChanged = Signal()
    audioSelectionRequested = Signal()
    catalogViewReset = Signal()
    batchInputLoaded = Signal(str)
    batchImportReady = Signal()
    batchImportCompleted = Signal()
    batchReviewChanged = Signal()
    batchFilterChanged = Signal()
    searchResetRequested = Signal()
    filterControlsReset = Signal()
    chartAnalysisChanged = Signal()
    chartAnalysisRequested = Signal()
    patternFinderChanged = Signal()

    def __init__(self, data_location: Path):
        super().__init__()
        self.data_location = Path(data_location)
        self.data_location.mkdir(parents=True, exist_ok=True)
        self.config_path = self.data_location / "settings.json"
        self.cache_path = self.data_location / "catalog_cache.sqlite3"
        self._songs_root = DEFAULT_SONGS_ROOT
        self._ui_zoom = 1.0
        self._last_playlist_folder = ""
        self._audio_candidates: list[Path] = []
        self._load_settings()
        self.songs_source = SongListModel(self)
        self.songs_proxy = SongFilterProxy(self)
        self.songs_proxy.setSourceModel(self.songs_source)
        self.playlist_model = PlaylistSongModel(self)
        self.batch_review_model = BatchReviewModel(self)
        self._catalog_rows: list[dict] = []
        self._playlist_rows: list[dict] = []
        self._playlists: list[dict] = []
        self._current_playlist_index = -1
        self._current_folder = ""
        self._current_playlist_name = "My Playlist"
        self._current_playlist_description = ""
        self._current_entries: list[dict[str, str]] = []
        self._status = "Choose your YataiDON Songs folder or start a library scan."
        self._busy = False
        self._shutting_down = False
        self._summary = ""
        self._selected_count = 0
        self._dirty = False
        self._playlist_arrange_index = 0
        self._batch_import_text = ""
        self._batch_import_summary = ""
        self._batch_auto_identities: list[str] = []
        self._platform_options = ["All platforms"]
        self._version_options = ["All versions"]
        self._category_options = list(CATEGORY_OPTIONS)
        self._scan_thread: QThread | None = None
        self._scan_worker: QObject | None = None
        self._chart_analysis_thread: QThread | None = None
        self._chart_analysis_worker: QObject | None = None
        self._chart_analysis_busy = False
        self._chart_analysis_json = "[]"
        self._chart_analysis_status = "No chart analyzed yet."
        self._chart_analysis_error = ""
        self._chart_analysis_progress = 0
        self._chart_analysis_progress_total = 0
        self._pattern_finder_thread: QThread | None = None
        self._pattern_finder_worker: QObject | None = None
        self._pattern_finder_busy = False
        self._pattern_finder_json = "{}"
        self._pattern_finder_status = "Whole-library analysis has not been run yet."
        self._pattern_finder_error = ""
        self._pattern_finder_progress = 0
        self._pattern_finder_progress_total = 0
        self._pattern_finder_scope_label = "No scope selected"
        self._load_saved_playlists()

    def _load_settings(self) -> None:
        if not self.config_path.is_file():
            return
        try:
            config = json.loads(self.config_path.read_text(encoding="utf-8"))
            root = Path(config.get("songs_root", ""))
            if root.is_dir():
                self._songs_root = root
            try:
                self._ui_zoom = min(1.5, max(0.8, float(config.get("ui_zoom", 1.0))))
            except (TypeError, ValueError):
                self._ui_zoom = 1.0
            self._last_playlist_folder = str(config.get("last_playlist_folder") or "")
        except Exception:
            pass

    def _save_settings(self) -> None:
        payload = {
            "songs_root": str(self._songs_root),
            "ui_zoom": self._ui_zoom,
            "last_playlist_folder": self._last_playlist_folder,
        }
        temp = self.config_path.with_suffix(".tmp")
        temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, self.config_path)
        
    @Property(str, notify=statusChanged)
    def status(self) -> str:
        return self._status

    @Property(str, notify=songsRootChanged)
    def songsRoot(self) -> str:  # noqa: N802 - QML API
        return str(self._songs_root)

    @Property(int, notify=songCountChanged)
    def songCount(self) -> int:  # noqa: N802 - QML API
        return len(self._catalog_rows)

    @Property("QStringList", notify=playlistNamesChanged)
    def playlistNames(self) -> list[str]:  # noqa: N802 - QML API
        return [str(row.get("name", row.get("folder", ""))) for row in self._playlists]

    @Property(int, notify=playlistChanged)
    def currentPlaylistIndex(self) -> int:  # noqa: N802 - QML API
        return self._current_playlist_index

    @Property(str, notify=playlistChanged)
    def currentPlaylistName(self) -> str:  # noqa: N802 - QML API
        return self._current_playlist_name

    @Property(str, notify=playlistChanged)
    def currentPlaylistDescription(self) -> str:  # noqa: N802 - QML API
        return self._current_playlist_description

    @Property(int, notify=playlistArrangeChanged)
    def playlistArrangeIndex(self) -> int:  # noqa: N802 - QML API
        return self._playlist_arrange_index

    @Property(bool, notify=busyChanged)
    def isBusy(self) -> bool:  # noqa: N802 - QML API
        return self._busy

    @Property("QStringList", notify=filtersChanged)
    def platformOptions(self) -> list[str]:  # noqa: N802 - QML API
        return self._platform_options

    @Property("QStringList", notify=filtersChanged)
    def versionOptions(self) -> list[str]:  # noqa: N802 - QML API
        return self._version_options

    @Property("QStringList", notify=filtersChanged)
    def categoryOptions(self) -> list[str]:  # noqa: N802 - QML API
        return self._category_options

    @Property(str, notify=summaryChanged)
    def summary(self) -> str:
        return self._summary

    @Property(int, notify=selectionChanged)
    def selectedCount(self) -> int:  # noqa: N802 - QML API
        return self._selected_count

    @Property(int, notify=playlistSelectionChanged)
    def playlistSelectedCount(self) -> int:  # noqa: N802 - QML API
        return self.playlist_model.selected_count

    @Property(bool, notify=dirtyChanged)
    def isDirty(self) -> bool:  # noqa: N802 - QML API
        return self._dirty

    @Property(int, notify=visibleCountChanged)
    def visibleSelectableCount(self) -> int:  # noqa: N802 - QML API
        return self._visible_selectable_count()

    @Property(float, notify=uiZoomChanged)
    def uiZoom(self) -> float:  # noqa: N802 - QML API
        return self._ui_zoom

    @Property("QStringList", notify=audioCandidatesChanged)
    def audioCandidates(self) -> list[str]:  # noqa: N802 - QML API
        return [path.name for path in self._audio_candidates]

    @Property(str, notify=batchReviewChanged)
    def batchImportSummary(self) -> str:  # noqa: N802 - QML API
        return self._batch_import_summary

    @Property(int, notify=batchReviewChanged)
    def batchSelectedCount(self) -> int:  # noqa: N802 - QML API
        return self.batch_review_model.selected_count

    @Property(int, notify=visibleCountChanged)
    def visibleCount(self) -> int:  # noqa: N802 - QML API
        return self.songs_proxy.rowCount()

    @Property(bool, notify=batchFilterChanged)
    def batchFilterActive(self) -> bool:  # noqa: N802 - QML API
        return self.songs_proxy.batch_active

    @Property(bool, notify=filtersChanged)
    def showSelected(self) -> bool:  # noqa: N802 - QML API
        return self.songs_proxy.show_selected

    @Property(bool, notify=chartAnalysisChanged)
    def chartAnalysisBusy(self) -> bool:  # noqa: N802 - QML API
        return self._chart_analysis_busy

    @Property(str, notify=chartAnalysisChanged)
    def chartAnalysisJson(self) -> str:  # noqa: N802 - QML API
        return self._chart_analysis_json

    @Property(str, notify=chartAnalysisChanged)
    def chartAnalysisStatus(self) -> str:  # noqa: N802 - QML API
        return self._chart_analysis_status

    @Property(str, notify=chartAnalysisChanged)
    def chartAnalysisError(self) -> str:  # noqa: N802 - QML API
        return self._chart_analysis_error

    @Property(int, notify=chartAnalysisChanged)
    def chartAnalysisProgress(self) -> int:  # noqa: N802 - QML API
        return self._chart_analysis_progress

    @Property(int, notify=chartAnalysisChanged)
    def chartAnalysisProgressTotal(self) -> int:  # noqa: N802 - QML API
        return self._chart_analysis_progress_total


    @Property(bool, notify=patternFinderChanged)
    def patternFinderBusy(self) -> bool:  # noqa: N802 - QML API
        return self._pattern_finder_busy

    @Property(str, notify=patternFinderChanged)
    def patternFinderJson(self) -> str:  # noqa: N802 - QML API
        return self._pattern_finder_json

    @Property(str, notify=patternFinderChanged)
    def patternFinderStatus(self) -> str:  # noqa: N802 - QML API
        return self._pattern_finder_status

    @Property(str, notify=patternFinderChanged)
    def patternFinderError(self) -> str:  # noqa: N802 - QML API
        return self._pattern_finder_error

    @Property(int, notify=patternFinderChanged)
    def patternFinderProgress(self) -> int:  # noqa: N802 - QML API
        return self._pattern_finder_progress

    @Property(int, notify=patternFinderChanged)
    def patternFinderProgressTotal(self) -> int:  # noqa: N802 - QML API
        return self._pattern_finder_progress_total


    @Property(int, notify=batchFilterChanged)
    def batchMatchTotalCount(self) -> int:  # noqa: N802 - QML API
        return len(self.songs_proxy.batch_identities)

    @Property(int, notify=batchReviewChanged)
    def batchAutoMatchCount(self) -> int:  # noqa: N802 - QML API
        return len(self._batch_auto_identities)

    def _set_playlist_arrange_index(self, index: int) -> None:
        index = max(0, int(index))
        if index != self._playlist_arrange_index:
            self._playlist_arrange_index = index
            self.playlistArrangeChanged.emit()

    def _mark_dirty(self) -> None:
        if not self._dirty:
            self._dirty = True
            self.dirtyChanged.emit()

    def _set_status(self, message: str) -> None:
        self._status = str(message)
        self.statusChanged.emit()

    def _warn(self, heading: str, message: str) -> None:
        """Raise a visible blocking/preventative warning and retain it in the footer."""
        self._set_status(message)
        if not self._shutting_down:
            self.warningRequested.emit(str(heading).upper(), str(message))

    def _load_saved_playlists(self) -> None:
        self._playlists = load_playlists_from_songs(self._songs_root)
        if self._playlists:
            target = self._last_playlist_folder.casefold()
            matching = next(
                (i for i, p in enumerate(self._playlists)
                if target and str(p.get("folder", "")).casefold() == target),
                0,
            )
            self._select_playlist_data(matching)
            if self._current_folder != self._last_playlist_folder:
                self._last_playlist_folder = self._current_folder
                self._save_settings()
        else:
            self._current_playlist_index = -1
            self._current_folder = ""
            self._current_playlist_name = "My Playlist"
            self._current_playlist_description = ""
            self._current_entries = []
            self._set_playlist_arrange_index(0)
            self._sync_playlist_model()
        self.playlistNamesChanged.emit()
        self.playlistChanged.emit()

    def _select_playlist_data(self, index: int) -> None:
        self._set_playlist_arrange_index(0)
        playlist = self._playlists[index]
        self._current_playlist_index = index
        self._current_folder = str(playlist.get("folder") or "")
        self._current_playlist_name = str(playlist.get("name") or self._current_folder)
        self._current_playlist_description = str(playlist.get("description") or "")
        self._current_entries = [
            {"hash": str(x.get("hash") or ""), "title": str(x.get("title") or ""),
             "subtitle": str(x.get("subtitle") or "")}
            for x in playlist.get("entries", [])
        ]
        self._dirty = False
        self.dirtyChanged.emit()
        self._playlist_rows = []  # Selection belongs to the playlist currently being edited.
        self._sync_playlist_model()

    def _catalog_identity_map(self) -> dict[tuple[str, str, str], dict]:
        return {
            (str(row.get("hash") or ""), str(row.get("title") or ""), str(row.get("subtitle") or "")): row
            for row in self._catalog_rows
        }

    def _sync_playlist_model(self) -> None:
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

    def _update_filter_options(self, result: dict) -> None:
        self._platform_options = ["All platforms"] + list(result.get("platforms", []))
        self._version_options = ["All versions"] + list(result.get("versions", []))
        self._category_options = list(CATEGORY_OPTIONS)
        self.filtersChanged.emit()

    @Slot()
    def refreshLibrary(self):  # noqa: N802 - QML API
        if self._pattern_finder_busy:
            self._set_status("Wait for whole-library DNA Explorer analysis to finish before refreshing Songs.")
            return
        if self._busy:
            return
        if not self._songs_root.is_dir():
            self._warn("SONGS FOLDER NOT FOUND", f"The configured Songs folder does not exist: {self._songs_root}. Choose the correct YataiDON Songs folder.")
            return
        self._busy = True
        self.busyChanged.emit()
        self._set_status("Scanning the full Songs library and loading ESE memberships…")
        thread = QThread(self)
        worker = ScanWorker(self._songs_root, self.cache_path)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_scan_finished)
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

    @Slot(dict)
    def _on_scan_finished(self, result: dict) -> None:
        self._catalog_rows = list(result.get("songs", []))
        self._selected_count = 0
        if self.songs_proxy.set_show_selected(False):
            self.filtersChanged.emit()
        if self.songs_proxy.clear_batch_filter():
            self.batchFilterChanged.emit()
        for row in self._catalog_rows:
            row["selected"] = False
        self.songs_source.setRows(self._catalog_rows)
        self.songs_proxy.invalidateFilter()
        self.songs_proxy.sort(-1, Qt.SortOrder.AscendingOrder)
        self.songs_proxy.sort(0, Qt.SortOrder.AscendingOrder)
        self._update_filter_options(result)
        self.catalogViewReset.emit()
        self.visibleCountChanged.emit()
        # A full scan is also the app's playlist refresh. Do not disturb an
        # unsaved draft, but reload saved playlists to pick up external edits.
        if self._current_folder:
            previous_folder = self._current_folder.casefold()
            was_dirty = self._dirty
            self._playlists = load_playlists_from_songs(self._songs_root)
            matching = next((i for i, p in enumerate(self._playlists)
                             if str(p.get("folder", "")).casefold() == previous_folder), None)
            if was_dirty:
                # Keep in-memory edits intact during a library refresh.
                self._current_playlist_index = matching if matching is not None else -1
                self._sync_playlist_model()
            elif matching is not None:
                self._select_playlist_data(matching)
            else:
                self._current_playlist_index = -1
                self._current_folder = ""
                self._current_entries = []
                self._dirty = False
                self.dirtyChanged.emit()
                self._sync_playlist_model()
            self.playlistNamesChanged.emit()
            self.playlistChanged.emit()
        self._summary = (
            f"{result.get('tja_files', 0):,} TJA files · {result.get('logical_songs', 0):,} catalog entries · "
            f"{result.get('playlistable', 0):,} playlistable · "
            f"{result.get('outside_ese_songs', 0):,} outside ESE · "
            f"{result.get('hashless', 0):,} without hashes · "
            f"{result.get('stale_db_cache', 0):,} stale DB stamps · "
            f"{result.get('parsed', 0):,} parsed / {result.get('reused', 0):,} reused"
        )
        self.summaryChanged.emit()
        self.songCountChanged.emit()
        note = result.get("database_note") or ""
        self._set_status(note or (
            f"Library ready. {result.get('ese_entries', 0):,} ESE memberships loaded; "
            f"{result.get('removed_cache_entries', 0):,} removed cache entries cleaned."
        ))

    @Slot(str)
    def _on_scan_failed(self, message: str) -> None:
        self._warn("LIBRARY SCAN FAILED", f"The library could not be scanned. Check the Songs folder and file permissions.\n\nDetails: {message}")

    @Slot()
    def _on_thread_finished(self) -> None:
        self._scan_worker = None
        self._scan_thread = None
        if self._busy:
            self._busy = False
            self.busyChanged.emit()

    @Slot(str)
    def chooseSongsRoot(self, path: str):  # noqa: N802 - QML API
        candidate = Path(str(path or "")).expanduser()
        if self._pattern_finder_busy:
            self._warn("ANALYSIS IN PROGRESS", "Wait for whole-library DNA Explorer analysis to finish before changing the Songs folder.")
            return
        if self._dirty:
            self._warn("SAVE OR REVERT FIRST", "You have unsaved playlist changes. Save or revert the current playlist before changing the Songs folder.")
            return
        if not candidate.is_dir():
            self._warn("FOLDER NOT FOUND", "The selected folder doesn't exist or is no longer accessible. Choose an existing YataiDON Songs folder.")
            return
        if not any(candidate.rglob("*.tja")):
            self._warn("NO TJA CHARTS FOUND", "The selected folder doesn't contain any .tja files. Choose the YataiDON Songs folder that contains your installed song library.")
            return
        self._songs_root = candidate
        self._save_settings()
        self.songsRootChanged.emit()
        self._catalog_rows = []
        if self.songs_proxy.set_show_selected(False):
            self.filtersChanged.emit()
        self.songs_source.setRows([])
        if self.songs_proxy.clear_batch_filter():
            self.batchFilterChanged.emit()
        self._current_folder = ""
        self._load_saved_playlists()
        self.refreshLibrary()

    @Slot(str)
    def setSearch(self, value: str):  # noqa: N802 - QML API
        normalized = normalize_search_query(value, minimum_characters=3)
        cleared_batch = False
        if normalized and self.songs_proxy.batch_active:
            cleared_batch = self.songs_proxy.clear_batch_filter()
        self.songs_proxy.set_search(value)
        if cleared_batch:
            self.batchFilterChanged.emit()
            self._set_status(
                "Search cleared the batch filter and returned to the full catalog.")
        self.visibleCountChanged.emit()
        self.catalogViewReset.emit()

    @Slot()
    def resetSearchAndBatch(self):  # noqa: N802 - QML API
        cleared_batch = self.songs_proxy.clear_batch_filter()
        had_query = bool(self.songs_proxy.query)
        self.songs_proxy.set_search("")
        self.searchResetRequested.emit()
        if cleared_batch:
            self.batchFilterChanged.emit()
        if cleared_batch or had_query:
            self.visibleCountChanged.emit()
            self.catalogViewReset.emit()
            self._set_status(
                "Search and batch filter reset. Checked songs were kept.")

    @Slot()
    def toggleShowSelected(self):  # noqa: N802 - QML API
        """Temporarily show checked catalog rows, overriding other filters."""
        enabled = not self.songs_proxy.show_selected
        self.songs_proxy.set_show_selected(enabled)
        self.filtersChanged.emit()
        self.visibleCountChanged.emit()
        self.catalogViewReset.emit()
        self._set_status(
            "Showing only checked songs; other filters are temporarily overridden."
            if enabled else "Showing the catalog with its current filters."
        )

    @Slot()
    def resetCatalogFilters(self):  # noqa: N802 - QML API
        """Clear catalog filters while preserving every checked song."""
        cleared_batch = self.songs_proxy.clear_batch_filter()
        self.songs_proxy.set_search("")
        self.songs_proxy.set_platform("All platforms")
        self.songs_proxy.set_version("All versions")
        self.songs_proxy.set_category("All categories")
        self.songs_proxy.set_show_selected(False)

        if cleared_batch:
            self.batchFilterChanged.emit()
        self.filtersChanged.emit()
        self.searchResetRequested.emit()
        self.filterControlsReset.emit()
        self.visibleCountChanged.emit()
        self.catalogViewReset.emit()
        self._set_status("Catalog filters reset. Checked songs were kept.")

    @Slot(str)
    def setPlatformFilter(self, value: str):  # noqa: N802 - QML API
        self.songs_proxy.set_platform(value)
        self.visibleCountChanged.emit()
        self.catalogViewReset.emit()

    @Slot(str)
    def setVersionFilter(self, value: str):  # noqa: N802 - QML API
        self.songs_proxy.set_version(value)
        self.visibleCountChanged.emit()
        self.catalogViewReset.emit()

    @Slot(str)
    def setCategoryFilter(self, value: str):  # noqa: N802 - QML API
        self.songs_proxy.set_category(value)
        self.visibleCountChanged.emit()
        self.catalogViewReset.emit()

    @Slot(str)
    def setSortKey(self, value: str):  # noqa: N802 - QML API
        self.songs_proxy.set_sort_key(value)
        self.catalogViewReset.emit()

    def _visible_source_rows(self) -> list[dict]:
        visible: list[dict] = []
        for row_index in range(self.songs_proxy.rowCount()):
            proxy_index = self.songs_proxy.index(row_index, 0)
            source_index = self.songs_proxy.mapToSource(proxy_index)
            if source_index.isValid():
                row = self.songs_source.rows[source_index.row()]
                if row.get("playlistable"):
                    visible.append(row)
        return visible

    def _visible_selectable_count(self) -> int:
        return len(self._visible_source_rows())

    @Slot(str, bool)
    def setSongSelected(self, identity: str, selected: bool):  # noqa: N802 - QML API
        self.songs_source.set_selected(identity, selected)
        self._selected_count = sum(bool(row.get("selected")) for row in self._catalog_rows)
        self.selectionChanged.emit()

    @Slot(str)
    def toggleSongSelected(self, identity: str):  # noqa: N802 - QML API
        row = self.songs_source.row_for_identity(identity)
        if not row or not row.get("playlistable"):
            return
        self.setSongSelected(identity, not bool(row.get("selected")))

    @Slot()
    def selectVisibleSongs(self):  # noqa: N802 - QML API
        visible_rows = self._visible_source_rows()
        self.songs_source.set_selected_many([row["identity"] for row in visible_rows], True)
        self._selected_count = sum(bool(row.get("selected")) for row in self._catalog_rows)
        self.selectionChanged.emit()
        self._set_status(f"Selected {len(visible_rows):,} visible playlistable chart(s).")

    @Slot()
    def clearSongSelection(self):  # noqa: N802 - QML API
        self.songs_source.clear_selected()
        self._selected_count = 0
        self.selectionChanged.emit()

    @Slot(str)
    def openSongFolder(self, identity: str):  # noqa: N802 - QML API
        """Open the directory containing the selected TJA chart."""
        row = self.songs_source.row_for_identity(identity)
        if not row:
            self._warn("SONG NOT IN CATALOG", "This chart is no longer in the current catalog. Refresh the library and try again.")
            return
        self._open_chart_folder(str(row.get("path") or ""))

    @Slot(str)
    def analyzeChart(self, identity: str):  # noqa: N802 - QML API
        if self._chart_analysis_busy:
            self._set_status("A CHART DNA analysis is already running.")
            return
        row = self.songs_source.row_for_identity(str(identity))
        if not row:
            self._warn("CHART NOT IN CATALOG", "Refresh the Songs library and try analyzing this chart again.")
            return
        raw_paths = row.get("paths") or [row.get("path")]
        paths = []
        seen = set()
        for raw_path in raw_paths:
            if not raw_path:
                continue
            path = Path(str(raw_path)).expanduser()
            key = os.path.normcase(os.path.abspath(str(path))).casefold()
            if key not in seen:
                seen.add(key)
                paths.append(str(path))
        if not paths:
            self._warn("TJA FILE NOT FOUND", "This catalog entry does not have a physical TJA path to analyze.")
            return

        self._chart_analysis_busy = True
        self._chart_analysis_json = "[]"
        self._chart_analysis_error = ""
        self._chart_analysis_progress = 0
        self._chart_analysis_progress_total = len(paths)
        self._chart_analysis_status = "Preparing chart analysis…"
        self.chartAnalysisChanged.emit()
        self.chartAnalysisRequested.emit()

        thread = QThread(self)
        worker = ChartAnalysisWorker(
            paths,
            self._songs_root,
            Path(__file__).resolve().parent / "tja_analysis",
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_chart_analysis_progress)
        worker.finished.connect(self._on_chart_analysis_finished)
        worker.failed.connect(self._on_chart_analysis_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_chart_analysis_thread_finished)
        self._chart_analysis_thread = thread
        self._chart_analysis_worker = worker
        thread.start()

    def _start_chart_analysis_paths(self, paths: list[str]) -> None:
        """Run read-only DNA analysis for already-resolved physical TJA paths."""
        if self._chart_analysis_busy:
            self._set_status("A CHART DNA analysis is already running.")
            return
        normalized: list[str] = []
        seen: set[str] = set()
        for raw_path in paths:
            path = Path(str(raw_path or "")).expanduser()
            try:
                path = path.resolve(strict=True)
            except (OSError, RuntimeError):
                continue
            if not path.is_file() or path.suffix.casefold() != ".tja":
                continue
            key = os.path.normcase(os.path.abspath(str(path))).casefold()
            if key not in seen:
                seen.add(key)
                normalized.append(str(path))
        if not normalized:
            self._warn("TJA FILE NOT FOUND", "No available physical TJA chart was found for DNA analysis.")
            return

        self._chart_analysis_busy = True
        self._chart_analysis_json = "[]"
        self._chart_analysis_error = ""
        self._chart_analysis_progress = 0
        self._chart_analysis_progress_total = len(normalized)
        self._chart_analysis_status = "Preparing chart analysis…"
        self.chartAnalysisChanged.emit()
        self.chartAnalysisRequested.emit()

        thread = QThread(self)
        worker = ChartAnalysisWorker(
            normalized,
            self._songs_root,
            Path(__file__).resolve().parent / "tja_analysis",
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_chart_analysis_progress)
        worker.finished.connect(self._on_chart_analysis_finished)
        worker.failed.connect(self._on_chart_analysis_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_chart_analysis_thread_finished)
        self._chart_analysis_thread = thread
        self._chart_analysis_worker = worker
        thread.start()

    @Slot(str)
    def analyzeChartPath(self, source_path: str):  # noqa: N802 - QML API
        """Open the DNA Profile for a chart path returned by DNA Explorer."""
        if self._chart_analysis_busy:
            self._set_status("A CHART DNA analysis is already running.")
            return

        try:
            root = self._songs_root.resolve(strict=True)
            chart = (root / Path(str(source_path or ""))).resolve(strict=True)
            chart.relative_to(root)
        except (OSError, RuntimeError, ValueError):
            self._warn(
                "CHART FILE NOT FOUND",
                "This DNA Explorer result no longer points to a chart inside the configured Songs folder.",
            )
            return

        if not chart.is_file() or chart.suffix.casefold() != ".tja":
            self._warn(
                "CHART FILE NOT FOUND",
                "This DNA Explorer result no longer points to an available TJA file.",
            )
            return

        target_key = os.path.normcase(os.path.abspath(str(chart))).casefold()
        for row in self.songs_source.rows:
            raw_paths = row.get("paths") or [row.get("path")]
            for raw_path in raw_paths:
                if not raw_path:
                    continue
                candidate = Path(str(raw_path)).expanduser()
                if not candidate.is_absolute():
                    candidate = root / candidate
                candidate_key = os.path.normcase(
                    os.path.abspath(str(candidate.resolve(strict=False)))
                ).casefold()
                if candidate_key == target_key:
                    identity = str(row.get("identity") or "")
                    if identity:
                        self.analyzeChart(identity)
                        return

        self._warn(
            "CHART NOT IN CATALOG",
            "This DNA Explorer result is no longer represented in the current Songs catalog. Refresh the library and try again.",
        )

    @Slot(int, int, str)
    def _on_chart_analysis_progress(self, current: int, total: int, source_path: str) -> None:
        self._chart_analysis_progress = int(current)
        self._chart_analysis_progress_total = int(total)
        self._chart_analysis_status = f"Analyzing {current:,} of {total:,}: {Path(source_path).name}"
        self.chartAnalysisChanged.emit()

    @Slot(list)
    def _on_chart_analysis_finished(self, results: list) -> None:
        self._chart_analysis_json = json.dumps(results, ensure_ascii=False, separators=(",", ":"))
        self._chart_analysis_busy = False
        errors = sum(bool(item.get("error")) for item in results)
        successful = len(results) - errors
        self._chart_analysis_status = (
            f"{successful:,} chart file(s) ready; {errors:,} error(s)."
            if errors else f"{successful:,} chart file(s) ready."
        )
        self.chartAnalysisChanged.emit()
        self._set_status("CHART DNA analysis ready." if not errors else "CHART DNA analysis completed with file errors.")

    @Slot(str)
    def _on_chart_analysis_failed(self, message: str) -> None:
        self._chart_analysis_error = str(message)
        self._chart_analysis_busy = False
        self._chart_analysis_status = "Chart analysis failed."
        self.chartAnalysisChanged.emit()
        self._set_status("CHART DNA analysis failed.")

    @Slot()
    def _on_chart_analysis_thread_finished(self) -> None:
        self._chart_analysis_worker = None
        self._chart_analysis_thread = None

    @Slot(str)
    def runPatternFinder(self, scope: str):  # noqa: N802 - QML API
        if self._pattern_finder_busy or self._chart_analysis_busy:
            self._set_status("A CHART DNA analysis is already running.")
            return
        if self._busy:
            self._set_status("Wait for the Songs catalog scan to finish before running DNA Explorer.")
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
            self._warn("INVALID DNA EXPLORER SCOPE", str(exc))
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
            persist_calibration=persist_calibration,
            logical_song_count=logical_song_count,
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

    @Slot(int, int, str)
    def _on_pattern_finder_progress(self, current: int, total: int, source_path: str) -> None:
        self._pattern_finder_progress = int(current)
        self._pattern_finder_progress_total = int(total)
        self._pattern_finder_status = f"Analyzing {self._pattern_finder_scope_label.lower()} {current:,} of {total:,}: {Path(source_path).name}"
        self.patternFinderChanged.emit()

    @Slot(dict)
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
            f"{self._pattern_finder_scope_label} DNA Explorer ready."
            if not errors else f"{self._pattern_finder_scope_label} DNA Explorer completed with file errors."
        )

    @Slot(str)
    def _on_pattern_finder_failed(self, message: str) -> None:
        self._pattern_finder_error = str(message)
        self._pattern_finder_busy = False
        self._pattern_finder_status = f"{self._pattern_finder_scope_label} analysis failed."
        self.patternFinderChanged.emit()
        self._set_status("DNA Explorer analysis failed.")

    @Slot()
    def _on_pattern_finder_thread_finished(self) -> None:
        self._pattern_finder_worker = None
        self._pattern_finder_thread = None

    @Slot(str)
    def analyzePatternChart(self, source_path: str):  # noqa: N802 - QML API
        """Open the DNA Profile for a relative chart path returned by DNA Explorer."""
        try:
            root = self._songs_root.resolve(strict=True)
            chart = (root / Path(str(source_path or ""))).resolve(strict=True)
            chart.relative_to(root)
        except (OSError, RuntimeError, ValueError):
            self._warn("CHART FILE NOT FOUND", "This DNA Explorer result no longer points to a chart inside the configured Songs folder.")
            return
        if not chart.is_file() or chart.suffix.casefold() != ".tja":
            self._warn("CHART FILE NOT FOUND", "This DNA Explorer result no longer points to an available TJA chart.")
            return
        self._start_chart_analysis_paths([str(chart)])

    @Slot(str)
    def openPatternChartFolder(self, source_path: str):  # noqa: N802 - QML API
        """Open the folder for a relative chart path from a DNA Explorer result."""
        try:
            root = self._songs_root.resolve(strict=True)
            chart = (root / Path(str(source_path))).resolve(strict=True)
            chart.relative_to(root)
        except (OSError, RuntimeError, ValueError):
            self._warn("CHART FOLDER NOT FOUND", "This DNA Explorer result no longer points to a chart inside the configured Songs folder.")
            return
        if not chart.is_file() or chart.suffix.casefold() != ".tja":
            self._warn("CHART FILE NOT FOUND", "This DNA Explorer result no longer points to an available TJA file.")
            return
        self._open_chart_folder(str(chart))


    @Slot(int)
    def openPlaylistSongFolder(self, index: int):  # noqa: N802 - QML API
        if not (0 <= index < len(self._playlist_rows)):
            return
        row = self._playlist_rows[index]
        chart_path = str(row.get("path") or "")
        if not chart_path:
            self._warn("CHART FILE NOT FOUND", "This playlist entry isn't currently present in the installed Songs folder, so its containing folder can't be opened.")
            return
        self._open_chart_folder(chart_path)

    def _open_chart_folder(self, chart_path: str) -> None:
        chart = Path(chart_path)
        folder = chart.parent
        if not chart.is_file() or not folder.is_dir():
            self._warn("SONG FOLDER NOT FOUND", f"The chart's containing folder is no longer available:\n{folder}")
            return
        try:
            # The app targets Windows; os.startfile delegates folder opening to Explorer.
            if hasattr(os, "startfile"):
                os.startfile(str(folder))
                self._set_status(f"Opened folder: {folder.name}")
                return
            opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        except OSError as exc:
            self._warn("COULD NOT OPEN SONG FOLDER", f"Windows couldn't open this folder:\n{folder}\n\n{exc}")
            return
        if opened:
            self._set_status(f"Opened folder: {folder.name}")
        else:
            self._warn("COULD NOT OPEN SONG FOLDER", f"The file manager couldn't open this folder:\n{folder}")

    @Slot(str)
    def playSong(self, identity: str):  # noqa: N802 - QML API
        row = self.songs_source.row_for_identity(identity)
        if not row:
            self._warn("SONG NOT IN CATALOG", "This chart is no longer in the current catalog. Refresh the library and try again.")
            return
        self._play_chart_audio(str(row.get("path") or ""), str(row.get("wave") or ""))

    @Slot(int)
    def analyzePlaylistSong(self, index: int):  # noqa: N802 - QML API
        """Open the DNA Profile for the physical chart used by a playlist row."""
        if not (0 <= index < len(self._playlist_rows)):
            return
        row = self._playlist_rows[index]
        chart_path = str(row.get("path") or "")
        if not chart_path:
            self._warn("CHART FILE NOT FOUND", "This playlist entry isn't currently present in the installed Songs folder, so it can't be analyzed.")
            return
        chart = Path(chart_path).expanduser()
        try:
            root = self._songs_root.resolve(strict=True)
            if not chart.is_absolute():
                chart = root / chart
            chart = chart.resolve(strict=True)
            chart.relative_to(root)
        except (OSError, RuntimeError, ValueError):
            self._warn("CHART FILE NOT FOUND", "This playlist entry no longer points to an available chart inside the configured Songs folder.")
            return
        if not chart.is_file() or chart.suffix.casefold() != ".tja":
            self._warn("CHART FILE NOT FOUND", "This playlist entry no longer points to an available TJA chart.")
            return
        self._start_chart_analysis_paths([str(chart)])

    @Slot(int)
    def playPlaylistSong(self, index: int):  # noqa: N802 - QML API
        if not (0 <= index < len(self._playlist_rows)):
            return
        row = self._playlist_rows[index]
        if not row.get("path"):
            self._warn("CHART FILE NOT FOUND", "This playlist entry isn't currently present in the installed Songs folder. It can stay in the playlist, but it can't be played from this installation.")
            return
        self._play_chart_audio(str(row["path"]), str(row.get("wave") or ""))

    def _play_chart_audio(self, chart_path: str, wave_reference: str = "") -> None:
        audio_path, candidates = resolve_chart_audio(chart_path, wave_reference)
        self._audio_candidates = candidates
        self.audioCandidatesChanged.emit()
        if audio_path:
            self._open_path(str(audio_path))
        elif candidates:
            self._set_status(
                f"Several audio files are in {Path(chart_path).parent.name}; choose the correct one to play."
            )
            self.audioSelectionRequested.emit()
        else:
            self._warn("NO AUDIO FILE FOUND", f"No supported audio file could be matched to {Path(chart_path).name}. Check that its WAVE file is present in the song folder.")

    @Slot(int)
    def openAudioCandidate(self, index: int):  # noqa: N802 - QML API
        if not (0 <= index < len(self._audio_candidates)):
            return
        target = self._audio_candidates[index]
        self._audio_candidates = []
        self.audioCandidatesChanged.emit()
        self._open_path(str(target))

    def _open_path(self, path: str) -> None:
        target = Path(path)
        if not target.is_file():
            self._warn("FILE NOT FOUND", f"The selected file no longer exists:\n{target}")
            return
        opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
        if opened:
            self._set_status(f"Opened {target.name}")
        else:
            self._warn("WINDOWS COULD NOT OPEN THIS FILE", f"Windows couldn't open {target.name} with its default application. Check that a default app is assigned to this file type.")


    @Slot(str)
    def loadBatchImportFile(self, file_path: str):  # noqa: N802 - QML API
        target = Path(str(file_path or "")).expanduser()
        if not target.is_file():
            self._warn("TEXT FILE NOT FOUND", f"The selected text file could not be found:\n{target}")
            return
        try:
            text, _encoding = read_text_file(target)
        except Exception as exc:
            self._warn("TEXT FILE COULDN'T BE READ", f"The selected list couldn't be read.\n\nDetails: {exc}")
            return
        self.batchInputLoaded.emit(text)
        self._set_status(f"Loaded batch song list from {target.name}")

    @Slot(str, result=bool)
    def analyzeBatchImport(self, text: str) -> bool:  # noqa: N802 - QML API
        if self._busy:
            self._warn("LIBRARY SCAN ALREADY RUNNING",
                       "Wait for the current library scan to finish before starting a batch import.")
            return False
        queries = parse_batch_titles(text)
        if not queries:
            self._warn("NO SONG TITLES FOUND",
                       "Paste one song title per line, or load a plain-text .txt file, before matching.")
            return False
        if not self._catalog_rows:
            self._warn("CATALOG NOT LOADED",
                       "No catalog songs are loaded yet. Refresh the library and try again.")
            return False

        # Clear any existing catalog selections before running the batch match.
        if self._selected_count:
            self.clearSongSelection()

        self._batch_import_text = str(text or "")
        self._busy = True
        self.busyChanged.emit()
        self._set_status(
            f"Matching {len(queries):,} title(s) against the indexed song catalog…")
        thread = QThread(self)
        worker = BatchMatchWorker(
            self._batch_import_text, list(self._catalog_rows))
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_batch_match_finished)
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

    @Slot(list)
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
                heading = f"REVIEW Â· {len(candidates)} POSSIBLE MATCHES"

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
                    "tja_title": " Â· ".join(str(value) for value in candidate.get("tja_titles", []) if value),
                    "subtitle": candidate.get("subtitle") or "",
                    "folder": " Â· ".join(str(value) for value in folders if value),
                    "file_details": " Â· ".join(str(value) for value in files if value),
                    "comment": " Â· ".join(str(value) for value in comments if value),
                    "category": " Â· ".join(str(value) for value in candidate.get("categories", []) if value),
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
            f"{len(groups):,} input entries Â· {len(auto_identities):,} unique exact match(es) accepted Â· "
            f"{review_count:,} need review Â· {not_found_count:,} not found. "
            "Unique exact matches are already accepted; only ambiguous, fuzzy, and missing entries need review."
        )
        self.batchReviewChanged.emit()
        self._set_status(
            f"Batch match complete. {len(auto_identities):,} exact match(es) accepted; "
            f"{review_count + not_found_count:,} entry/entries need review."
        )
        self.batchImportReady.emit()
    @Slot()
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
                "Previous catalog filters were cleared; search or click Ã— to reset the batch view."
            )
        return True
    @Slot(int, bool)
    def setBatchCandidateSelected(self, row_index: int, selected: bool):  # noqa: N802 - QML API
        if self.batch_review_model.set_selected(row_index, selected):
            self.batchReviewChanged.emit()

    @Slot()
    def addSelectedSongs(self):  # noqa: N802 - QML API
        selected = [row for row in self._catalog_rows if row.get("selected")]
        if not selected:
            self._warn("NO SONGS SELECTED", "Select one or more songs in the catalog before choosing ADD SELECTED.")
            return
        existing = {
            (entry["hash"], entry["title"], entry["subtitle"])
            for entry in self._current_entries
        }
        added = 0
        blocked = 0
        for song in selected:
            if not song.get("playlistable"):
                blocked += 1
                continue
            entry = {
                "hash": str(song.get("hash") or ""),
                "title": str(song.get("title") or ""),
                "subtitle": str(song.get("subtitle") or ""),
            }
            identity = (entry["hash"], entry["title"], entry["subtitle"])
            if identity in existing:
                continue
            existing.add(identity)
            self._current_entries.append(entry)
            added += 1
        self.songs_source.clear_selected()
        self._selected_count = 0
        self.selectionChanged.emit()
        if added:
            self._mark_dirty()
            self._set_playlist_arrange_index(0)
        self._sync_playlist_model()
        if blocked:
            self._warn(
                "SOME CHARTS COULDN'T BE ADDED",
                f"{added:,} chart(s) were added. {blocked:,} chart(s) were skipped because they don't have a valid YataiDON chart hash. Those files can still be browsed and played, but YataiDON's playlist format can't represent them."
            )
        else:
            self._set_status(f"Added {added} song(s). Existing duplicates within this playlist were skipped.")

    @Slot(str, result=bool)
    def addPatternFinderMatches(self, source_paths_json: str) -> bool:  # noqa: N802 - QML API
        """Append selected DNA Explorer matches to the current playlist."""
        try:
            source_paths = json.loads(str(source_paths_json or "[]"))
        except (TypeError, ValueError, json.JSONDecodeError):
            self._warn("INVALID PATTERN SELECTION", "The selected DNA Explorer paths could not be read.")
            return False
        if not isinstance(source_paths, list) or not source_paths:
            self._warn("NO PATTERN MATCHES SELECTED", "Select one or more matching chart paths first.")
            return False
        if len(source_paths) > 10000:
            self._warn("TOO MANY PATTERN MATCHES", "Select no more than 10,000 chart paths in one operation.")
            return False

        try:
            resolution = resolve_pattern_playlist_rows(
                source_paths,
                self._catalog_rows,
                self._songs_root,
            )
        except (OSError, RuntimeError, ValueError) as exc:
            self._warn("COULD NOT RESOLVE PATTERN MATCHES", str(exc))
            return False

        songs = list(resolution.get("songs") or [])
        if not songs:
            missing = int(resolution.get("missing_paths") or 0)
            rejected = int(resolution.get("rejected_paths") or 0)
            self._warn(
                "NO MATCHES IN CURRENT CATALOG",
                "None of the selected DNA Explorer paths resolve to available catalog charts. "
                f"{missing:,} missing and {rejected:,} invalid path(s) were ignored.",
            )
            return False

        result = append_pattern_match_songs(self._current_entries, songs)
        added = int(result["added"])
        already_present = int(result["already_present"])
        not_playlistable = int(result["not_playlistable"])
        missing = int(resolution.get("missing_paths") or 0)
        rejected = int(resolution.get("rejected_paths") or 0)
        collapsed = int(resolution.get("duplicate_paths") or 0) + int(resolution.get("duplicate_songs") or 0)

        if added:
            self._mark_dirty()
            self._set_playlist_arrange_index(0)
            self._sync_playlist_model()

        details = (
            f"Added {added:,} chart(s). "
            f"{already_present:,} were already in the playlist; "
            f"{not_playlistable:,} lacked a usable YataiDON hash; "
            f"{missing:,} were unavailable; {rejected:,} invalid path(s) were ignored."
        )
        if not_playlistable or missing or rejected:
            self._warn("PATTERN MATCHES PARTIALLY ADDED", details)
        else:
            self._set_status(details + (f" {collapsed:,} overlapping/duplicate match row(s) were collapsed." if collapsed else ""))
        return True


    @Slot(int)
    def removePlaylistSong(self, index: int):  # noqa: N802 - QML API
        if 0 <= index < len(self._current_entries):
            del self._current_entries[index]
            self._mark_dirty()
            self._set_playlist_arrange_index(0)
            self._sync_playlist_model()

    @Slot()
    def unloadAllPlaylistSongs(self):  # noqa: N802 - QML API
        if not self._current_entries:
            self._set_status("The current playlist is already empty.")
            return
        removed = len(self._current_entries)
        self._current_entries = []
        self._mark_dirty()
        self._set_playlist_arrange_index(0)
        self._sync_playlist_model()
        self._set_status(f"Unloaded {removed:,} track(s). Save Playlist to write the empty list to disk.")

    @Slot(int, int)
    def movePlaylistSong(self, index: int, delta: int):  # noqa: N802 - QML API
        self.reorderPlaylistSong(index, index + delta)

    @Slot(int, int)
    def reorderPlaylistSong(self, source_index: int, target_index: int):  # noqa: N802 - QML API
        count = len(self._current_entries)
        if not (0 <= int(source_index) < count):
            return
        source_index = int(source_index)
        target_index = max(0, min(int(target_index), count - 1))
        if source_index == target_index:
            return
        # Move the visible Qt model row with beginMoveRows/endMoveRows rather
        # than resetting the entire ListView. _playlist_rows is the very same
        # list object passed to PlaylistSongModel.setRows(), so the model move
        # has already reordered it. Moving _playlist_rows again would undo or
        # corrupt the visible order without emitting Qt model notifications.
        if not self.playlist_model.move_row(source_index, target_index):
            return
        move_list_item(self._current_entries, source_index, target_index)
        self._mark_dirty()
        self._set_playlist_arrange_index(0)

    @Slot()
    def setPlaylistManualOrder(self):  # noqa: N802 - QML API
        self._set_playlist_arrange_index(0)
        self._set_status("Manual playlist order. Drag tracks or use the arrow buttons to adjust it.")

    @Slot(str)
    def arrangePlaylist(self, sort_key: str):  # noqa: N802 - QML API
        sort_key = str(sort_key or "title").casefold().replace("_", " ")
        arrange_indexes = {
            "title": 1, "artist": 2, "modified": 3, "category": 4,
            "genre": 5, "ese version": 6, "song folder": 7, "difficulty": 8,
        }
        labels = {
            "title": "Title", "artist": "Artist / Subtitle",
            "modified": "Last Modified", "category": "Category",
            "genre": "Genre", "ese version": "ESE Version",
            "song folder": "Song Folder", "difficulty": "Difficulty",
        }
        if sort_key not in arrange_indexes:
            self._warn("INVALID PLAYLIST ARRANGEMENT", "Choose one of the available Arrange By options.")
            return

        arranged = sort_playlist_entries(self._current_entries, self._catalog_rows, sort_key)
        previous_order = [
            (row.get("hash", ""), row.get("title", ""), row.get("subtitle", ""))
            for row in self._current_entries
        ]
        next_order = [
            (row.get("hash", ""), row.get("title", ""), row.get("subtitle", ""))
            for row in arranged
        ]
        self._set_playlist_arrange_index(arrange_indexes[sort_key])
        if previous_order != next_order:
            self._current_entries = arranged
            self._mark_dirty()
            self._sync_playlist_model()
            self._set_status(
                f"Playlist arranged by {labels[sort_key]}. Drag tracks or use the arrows to fine-tune the order; save to keep the changes."
            )
        else:
            self._set_status(f"Playlist is already arranged by {labels[sort_key]}.")

    @Slot()
    def newPlaylist(self):  # noqa: N802 - QML API
        if self._dirty:
            self._warn("SAVE OR REVERT FIRST", "This playlist has unsaved changes. Save or revert it before starting a new playlist.")
            return
        names = {name.casefold() for name in self.playlistNames}
        base = "New Playlist"
        candidate = base
        suffix = 2
        while candidate.casefold() in names:
            candidate = f"{base} {suffix}"
            suffix += 1
        self._current_playlist_index = -1
        self._current_folder = ""
        self._current_playlist_name = candidate
        self._current_playlist_description = ""
        self._current_entries = []
        self._dirty = False
        self._set_playlist_arrange_index(0)
        self.dirtyChanged.emit()
        self._sync_playlist_model()
        self.playlistChanged.emit()
        self._set_status("New playlist draft. Add songs, edit its name, then save.")

    @Slot(int)
    def selectPlaylist(self, index: int):  # noqa: N802 - QML API
        if not (0 <= index < len(self._playlists)):
            return
        if index == self._current_playlist_index:
            self.playlistChanged.emit()
            return
        if self._dirty:
            self._warn("SAVE OR REVERT FIRST", "You have unsaved changes in the current playlist. Save or revert them before switching to another playlist.")
            self.playlistChanged.emit()
            return
        self._select_playlist_data(index)
        self._last_playlist_folder = self._current_folder
        self._save_settings()
        self.playlistChanged.emit()

    @Slot(str)
    def setCurrentPlaylistName(self, value: str):  # noqa: N802 - QML API
        # Ignore accidental whitespace at the beginning/end of the entry while
        # preserving spaces between words in the playlist name.
        value = str(value).strip()
        if value != self._current_playlist_name:
            self._current_playlist_name = value
            self._mark_dirty()

    @Slot(str)
    def setCurrentPlaylistDescription(self, value: str):  # noqa: N802 - QML API
        value = str(value)
        if value != self._current_playlist_description:
            self._current_playlist_description = value
            self._mark_dirty()

    @Slot(float)
    def setUiZoom(self, value: float):  # noqa: N802 - QML API
        zoom = round(min(1.5, max(0.8, float(value))), 2)
        if abs(zoom - self._ui_zoom) >= 0.005:
            self._ui_zoom = zoom
            self._save_settings()
            self.uiZoomChanged.emit()

    @Slot()
    def savePlaylist(self):  # noqa: N802 - QML API
        try:
            name = validate_playlist_name(self._current_playlist_name)
            # Keep the displayed/property value consistent with the folder name
            # that is actually written to disk.
            if name != self._current_playlist_name:
                self._current_playlist_name = name
                self.playlistChanged.emit()
            root = self._songs_root / "TJAPlaylister"
            old_folder = root / self._current_folder if self._current_folder else None
            new_folder = root / name
            if new_folder.exists() and old_folder and path_key(new_folder) != path_key(old_folder):
                self._warn("PLAYLIST NAME ALREADY IN USE", f"A playlist named '{name}' already exists. Choose a different name or open the existing playlist.")
                return
            if new_folder.exists() and not old_folder and any(
                p.is_dir() and p.name.casefold() == name.casefold() for p in root.iterdir()
            ):
                self._warn("PLAYLIST NAME ALREADY IN USE", f"A playlist named '{name}' already exists. Choose a different name or open the existing playlist.")
                return
            saved_dir = write_playlist_for_songs(
                self._songs_root, name, self._current_playlist_description, self._current_entries
            )
            if old_folder and path_key(old_folder) != path_key(saved_dir) and old_folder.is_dir():
                # Only delete the two files owned by this app; preserve any
                # unrelated user files that happen to live in the folder.
                (old_folder / "box.def").unlink(missing_ok=True)
                (old_folder / "song_list.txt").unlink(missing_ok=True)
                try:
                    old_folder.rmdir()
                except OSError:
                    pass
            self._playlists = load_playlists_from_songs(self._songs_root)
            wanted = saved_dir.name.casefold()
            selected = next((i for i, p in enumerate(self._playlists)
                             if str(p.get("folder", "")).casefold() == wanted), -1)
            if selected >= 0:
                self._select_playlist_data(selected)
            self._last_playlist_folder = self._current_folder
            self._save_settings()
            self._dirty = False
            self.dirtyChanged.emit()
            self.playlistNamesChanged.emit()
            self.playlistChanged.emit()
            self._set_status(f"Saved playlist '{name}' ({len(self._current_entries)} songs).")
        except Exception as exc:
            self._warn("PLAYLIST COULDN'T BE SAVED", f"The playlist wasn't written to disk. Your current draft is still loaded.\n\nDetails: {exc}")

    @Slot()
    def deletePlaylist(self):  # noqa: N802 - QML API
        if self._dirty:
            self._warn("SAVE OR REVERT FIRST", "This playlist has unsaved changes. Save or revert them before deleting the playlist.")
            return
        if not self._current_folder:
            self._warn("UNSAVED PLAYLIST DRAFT", "This playlist hasn't been saved yet, so there are no playlist files to delete. Save it first or discard the draft with REVERT.")
            return
        folder = self._songs_root / "TJAPlaylister" / self._current_folder
        try:
            (folder / "box.def").unlink(missing_ok=True)
            (folder / "song_list.txt").unlink(missing_ok=True)
            try:
                folder.rmdir()
            except OSError:
                pass
            self._playlists = load_playlists_from_songs(self._songs_root)
            if self._playlists:
                self._select_playlist_data(0)
            else:
                self._current_playlist_index = -1
                self._current_folder = ""
                self._current_playlist_name = "My Playlist"
                self._current_playlist_description = ""
                self._current_entries = []
                self._dirty = False
                self.dirtyChanged.emit()
                self._sync_playlist_model()
            
            self.playlistNamesChanged.emit()
            self.playlistChanged.emit()
            self._set_status("Playlist deleted. Other files in its folder, if any, were preserved.")
        except Exception as exc:
            self._warn("PLAYLIST COULDN'T BE DELETED", f"The playlist files could not be removed.\n\nDetails: {exc}")
        self._last_playlist_folder = self._current_folder
        self._save_settings()
        
    @Slot()
    def revertPlaylist(self):  # noqa: N802 - QML API
        if self._current_folder:
            folder = self._current_folder.casefold()
            self._playlists = load_playlists_from_songs(self._songs_root)
            selected = next((i for i, p in enumerate(self._playlists)
                             if str(p.get("folder", "")).casefold() == folder), None)
            if selected is not None:
                self._select_playlist_data(selected)
            else:
                self._current_folder = ""
                self._current_playlist_index = -1
                self._current_playlist_name = "My Playlist"
                self._current_playlist_description = ""
                self._current_entries = []
                self._dirty = False
                self.dirtyChanged.emit()
                self._sync_playlist_model()
                self.playlistChanged.emit()
        else:
            self._current_playlist_name = "My Playlist"
            self._current_playlist_description = ""
            self._current_entries = []
            self._dirty = False
            self.dirtyChanged.emit()
            self._sync_playlist_model()
            self.playlistChanged.emit()
        self._set_status("Unsaved playlist changes reverted.")

    @Slot()
    def selectFirstPlaylist(self):  # noqa: N802 - QML API
        if self._playlists:
            self.selectPlaylist(0)

    @Slot()
    def prepareForShutdown(self):  # noqa: N802 - QML API
        """Mark teardown before QML begins destroying its bindings."""
        self._shutting_down = True
        thread = self._scan_thread
        if thread is not None and thread.isRunning():
            thread.requestInterruption()
            # The current scanner is finite and read-only; let it finish before
            # the application destroys its QObject tree.
            thread.wait(5000)
        chart_thread = self._chart_analysis_thread
        if chart_thread is not None and chart_thread.isRunning():
            chart_thread.requestInterruption()
            # Chart analysis is read-only and must finish before Qt teardown.
            chart_thread.wait(5000)
        pattern_thread = self._pattern_finder_thread
        if pattern_thread is not None and pattern_thread.isRunning():
            pattern_thread.wait()
