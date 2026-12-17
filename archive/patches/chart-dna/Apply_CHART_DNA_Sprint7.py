#!/usr/bin/env python3
"""Install CHART DNA Sprint 7: turn Pattern Finder matches into playlist tracks."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "tja_playlister_app.py"
QML = ROOT / "qml" / "Main.qml"
TEST_PAYLOADS = (
    "test_tja_playlister_pattern_actions.py",
    "test_tja_playlister_pattern_playlist_ui_contract.py",
)
MARKER = "SPRINT7_PATTERN_PLAYLIST_ACTIONS_VERSION = 1"


class PatchError(RuntimeError):
    pass


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise PatchError(f"Expected exactly one {label} anchor, found {count}.")
    return source.replace(old, new, 1)


def write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    try:
        temp.write_text(content, encoding="utf-8", newline="")
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def patch_app(source: str) -> str:
    if MARKER in source:
        return source

    source = replace_once(
        source,
        "from tja_playlister_pattern_finder import analyze_library_patterns, resolve_pattern_scope_paths\n",
        "from tja_playlister_pattern_finder import analyze_library_patterns, resolve_pattern_scope_paths\n"
        "from tja_playlister_pattern_actions import append_pattern_match_songs, resolve_pattern_playlist_rows\n"
        f"# {MARKER}\n",
        "Pattern Finder import",
    )

    method = '''    @Slot(str, result=bool)
    def addPatternFinderMatches(self, source_paths_json: str) -> bool:  # noqa: N802 - QML API
        """Append selected Pattern Finder matches to the current playlist."""
        try:
            source_paths = json.loads(str(source_paths_json or "[]"))
        except (TypeError, ValueError, json.JSONDecodeError):
            self._warn("INVALID PATTERN SELECTION", "The selected Pattern Finder paths could not be read.")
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
                "None of the selected Pattern Finder paths resolve to available catalog charts. "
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


'''
    anchor = "    @Slot(int)\n    def removePlaylistSong(self, index: int):  # noqa: N802 - QML API\n"
    source = replace_once(source, anchor, method + anchor, "playlist removal method")
    try:
        compile(source, str(APP), "exec")
    except SyntaxError as exc:
        raise PatchError(f"The patched Python application does not compile: {exc}") from exc
    return source


def patch_qml(source: str) -> str:
    if MARKER in source:
        return source

    source = replace_once(
        source,
        '''        property string selectedPatternKey: ""
        property int kindIndex: 0
        property int scopeIndex: 0
''',
        '''        property string selectedPatternKey: ""
        property int kindIndex: 0
        property int scopeIndex: 0
        property var selectedMatchPaths: []

        // SPRINT7_PATTERN_PLAYLIST_ACTIONS_VERSION = 1
''',
        "Pattern Finder selection state",
    )

    functions = '''        function setSelectedPattern(key) {
            const next = String(key || "")
            if (next !== selectedPatternKey)
                selectedMatchPaths = []
            selectedPatternKey = next
        }

        function isMatchSelected(sourcePath) {
            return selectedMatchPaths.indexOf(String(sourcePath || "")) >= 0
        }

        function toggleMatch(sourcePath) {
            const path = String(sourcePath || "")
            if (!path)
                return
            const next = selectedMatchPaths.slice(0)
            const index = next.indexOf(path)
            if (index >= 0)
                next.splice(index, 1)
            else
                next.push(path)
            selectedMatchPaths = next
        }

        function visibleMatchPaths() {
            const pattern = selectedPattern()
            const charts = pattern && pattern.charts ? pattern.charts : []
            const paths = []
            for (let i = 0; i < charts.length; i++) {
                const path = String(charts[i].source_path || "")
                if (path && paths.indexOf(path) < 0)
                    paths.push(path)
            }
            return paths
        }

        function selectAllVisibleMatches() {
            selectedMatchPaths = visibleMatchPaths()
        }

        function clearMatchSelection() {
            selectedMatchPaths = []
        }

'''
    background_anchor = '        background: Rectangle { color: "#050505"; border.color: window.taikoYellow; border.width: 1; radius: 0 }\n'
    source = replace_once(source, background_anchor, functions + background_anchor, "Pattern Finder dialog background")

    source = replace_once(
        source,
        '                        Text { text: "MATCHING CHART PATHS"; color: window.taikoYellow; font.bold: true; font.pixelSize: 10 }\n',
        '''                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                Layout.fillWidth: true
                                text: "MATCHING CHART PATHS · " + patternFinderDialog.visibleMatchPaths().length
                                color: window.taikoYellow
                                font.bold: true
                                font.pixelSize: 10
                            }
                            FlatButton {
                                text: "SELECT ALL"
                                accent: window.blue
                                quiet: true
                                enabled: patternFinderDialog.visibleMatchPaths().length > 0
                                onClicked: patternFinderDialog.selectAllVisibleMatches()
                            }
                            FlatButton {
                                text: "CLEAR"
                                accent: window.line
                                quiet: true
                                enabled: patternFinderDialog.selectedMatchPaths.length > 0
                                onClicked: patternFinderDialog.clearMatchSelection()
                            }
                            FlatButton {
                                text: "ADD " + patternFinderDialog.selectedMatchPaths.length + " TO PLAYLIST"
                                accent: window.taikoYellow
                                enabled: patternFinderDialog.selectedMatchPaths.length > 0
                                         && !bridge.patternFinderBusy && !bridge.chartAnalysisBusy && !bridge.isBusy
                                onClicked: {
                                    const completed = bridge.addPatternFinderMatches(JSON.stringify(patternFinderDialog.selectedMatchPaths))
                                    if (completed)
                                        patternFinderDialog.clearMatchSelection()
                                }
                            }
                        }
''',
        "Pattern Finder match actions",
    )

    source = replace_once(
        source,
        '''                                        color: "#151515"
                                        border.color: window.line
''',
        '''                                        color: patternFinderDialog.isMatchSelected(modelData.source_path) ? "#211c10" : "#151515"
                                        border.color: patternFinderDialog.isMatchSelected(modelData.source_path) ? window.taikoYellow : window.line
''',
        "Pattern Finder selected match outline",
    )

    # Match selections belong to the currently displayed signature. Clear them
    # whenever the signature changes or a new analysis replaces the result set.
    source = replace_once(
        source,
        '''                                    onTapped: patternFinderDialog.selectedPatternKey = patternFinderDialog.patternKey(modelData)
''',
        '''                                    onTapped: patternFinderDialog.setSelectedPattern(patternFinderDialog.patternKey(modelData))
''',
        "Pattern Finder signature selection reset",
    )
    source = replace_once(
        source,
        '''                    onActivated: function(index) { patternFinderDialog.scopeIndex = index }
''',
        '''                    onActivated: function(index) {
                        patternFinderDialog.scopeIndex = index
                        patternFinderDialog.clearMatchSelection()
                    }
''',
        "Pattern Finder scope selection reset",
    )

    source = replace_once(
        source,
        '''                        patternFinderDialog.selectedPatternKey = ""
                        patternFinderDialog.refreshData()
''',
        '''                        patternFinderDialog.clearMatchSelection()
                        patternFinderDialog.setSelectedPattern("")
                        patternFinderDialog.refreshData()
''',
        "Pattern Finder kind filter selection reset",
    )
    source = replace_once(
        source,
        '''            if (!rows.some(function(item) { return patternKey(item) === selectedPatternKey }))
                selectedPatternKey = rows.length ? patternKey(rows[0]) : ""
''',
        '''            if (!rows.some(function(item) { return patternKey(item) === selectedPatternKey }))
                setSelectedPattern(rows.length ? patternKey(rows[0]) : "")
''',
        "Pattern Finder refresh selection reset",
    )
    source = replace_once(
        source,
        '''                        if (!rows.some(function(item) { return patternFinderDialog.patternKey(item) === patternFinderDialog.selectedPatternKey }))
                            patternFinderDialog.selectedPatternKey = rows.length ? patternFinderDialog.patternKey(rows[0]) : ""
''',
        '''                        if (!rows.some(function(item) { return patternFinderDialog.patternKey(item) === patternFinderDialog.selectedPatternKey }))
                            patternFinderDialog.setSelectedPattern(rows.length ? patternFinderDialog.patternKey(rows[0]) : "")
''',
        "Pattern Finder search selection reset",
    )
    source = replace_once(
        source,
        '''                    onClicked: bridge.runPatternFinder(patternFinderDialog.scopeCode())
''',
        '''                    onClicked: {
                        patternFinderDialog.clearMatchSelection()
                        bridge.runPatternFinder(patternFinderDialog.scopeCode())
                    }
''',
        "Pattern Finder scan selection reset",
    )

    source = replace_once(
        source,
        '''                                                FlatButton {
                                                    text: "OPEN FOLDER"
''',
        '''                                                FlatButton {
                                                    text: patternFinderDialog.isMatchSelected(modelData.source_path) ? "SELECTED" : "SELECT"
                                                    accent: window.taikoYellow
                                                    quiet: true
                                                    onClicked: patternFinderDialog.toggleMatch(modelData.source_path)
                                                }
                                                FlatButton {
                                                    text: "OPEN FOLDER"
''',
        "Pattern Finder per-match selection button",
    )
    return source


def install_test_payloads() -> None:
    tests_dir = ROOT / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)
    for filename in TEST_PAYLOADS:
        staged = ROOT / filename
        destination = tests_dir / filename
        if not staged.is_file():
            if destination.is_file():
                continue
            raise PatchError(f"Missing test payload: {filename}")
        content = staged.read_text(encoding="utf-8")
        if destination.exists():
            existing = destination.read_text(encoding="utf-8")
            if existing != content:
                raise PatchError(f"Refusing to overwrite a different existing test: {destination}")
        else:
            write_atomic(destination, content)
        staged.unlink()


def main() -> int:
    if not APP.is_file() or not QML.is_file():
        print("ERROR: Extract this ZIP into the TJAPlaylister project root.")
        return 1

    try:
        app_source = APP.read_text(encoding="utf-8")
        qml_source = QML.read_text(encoding="utf-8")
        updated_app = patch_app(app_source)
        updated_qml = patch_qml(qml_source)
        if updated_app != app_source:
            write_atomic(APP, updated_app)
        if updated_qml != qml_source:
            write_atomic(QML, updated_qml)
        install_test_payloads()
    except (OSError, UnicodeError, PatchError) as exc:
        print(f"ERROR: {exc}")
        print("No further files were changed after the reported error.")
        return 1

    print("CHART DNA Sprint 7 applied.")
    print("Pattern Finder matches can now be selected and appended to the current playlist.")
    print("Repeated course/branch rows and duplicate physical chart copies are collapsed.")
    print("Existing playlist order is preserved; unplayable or stale matches are reported.")
    print("New tests were installed under .\\tests.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
