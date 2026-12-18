#!/usr/bin/env python3
"""Add DNA Explorer sorting/filters and open Chart DNA on song-card double-click.

Targets the current TJAPlaylister project layout. The patch is idempotent and
creates timestamped backups for every modified file.
"""
from __future__ import annotations

import argparse
import ast
import shutil
import sys
from datetime import datetime
from pathlib import Path

PATCH_NAME = "DNA_Explorer_Controls_and_DoubleClick"


def replace_once(source: str, old: str, new: str, label: str) -> tuple[str, bool]:
    count = source.count(old)
    if count == 0:
        if new in source:
            return source, False
        raise RuntimeError(f"Could not find expected insertion anchor for {label}.")
    if count != 1:
        raise RuntimeError(f"Expected one anchor for {label}; found {count}.")
    return source.replace(old, new, 1), True


def write_with_backup(root: Path, relative: str, content: str, backup_root: Path) -> bool:
    target = root / relative
    original = target.read_text(encoding="utf-8")
    if original == content:
        return False
    backup = backup_root / relative
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target, backup)
    target.write_text(content, encoding="utf-8", newline="\n")
    return True


def patch_pattern_index(source: str) -> tuple[str, list[str]]:
    changed: list[str] = []

    if "INDEX_SCHEMA_VERSION = 2" in source:
        source = source.replace("INDEX_SCHEMA_VERSION = 2", "INDEX_SCHEMA_VERSION = 3", 1)
        changed.append("pattern-index schema version")
    elif "INDEX_SCHEMA_VERSION = 3" not in source:
        raise RuntimeError("Unexpected pattern-index schema version; refusing to edit.")

    metrics_anchor = '                density_value = _finite_number(_mapping(metrics.get("density")).get("average_nps"))\n'
    metrics_insert = metrics_anchor + '''                note_metrics = _mapping(metrics.get("notes"))
                complexity_value = _finite_number(level)
                don_ratio_value = _finite_number(note_metrics.get("don_ratio"))
                total_hits_value = _finite_number(note_metrics.get("total_hits"))
'''
    if "complexity_value = _finite_number(level)" not in source:
        source, did = replace_once(source, metrics_anchor, metrics_insert, "chart sort metrics")
        if did:
            changed.append("chart sort metrics")

    row_anchor = '''                                "level": level,
                                "scope": scope_label,
                                "count": 0,
                                "sample_occurrences": [],
'''
    row_insert = '''                                "level": level,
                                "complexity": complexity_value,
                                "don_ratio": don_ratio_value,
                                "average_nps": density_value,
                                "total_hits": int(total_hits_value) if total_hits_value is not None else 0,
                                "scope": scope_label,
                                "count": 0,
                                "sample_occurrences": [],
'''
    if '"complexity": complexity_value' not in source:
        source, did = replace_once(source, row_anchor, row_insert, "per-chart DNA sort values")
        if did:
            changed.append("per-chart DNA sort values")

    aggregate_anchor = '''        bucket["match_count"] = len(chart_rows)
        bucket["chart_count"] = len({str(row.get("source_path") or "").casefold() for row in chart_rows})
        patterns.append(bucket)
'''
    aggregate_insert = '''        bucket["match_count"] = len(chart_rows)
        bucket["chart_count"] = len({str(row.get("source_path") or "").casefold() for row in chart_rows})
        complexity_values = [
            value for row in chart_rows
            if (value := _finite_number(row.get("complexity"))) is not None
        ]
        don_ratio_values = [
            value for row in chart_rows
            if (value := _finite_number(row.get("don_ratio"))) is not None
        ]
        bucket["average_complexity"] = round(statistics.fmean(complexity_values), 3) if complexity_values else None
        bucket["average_don_ratio"] = round(statistics.fmean(don_ratio_values), 4) if don_ratio_values else None
        patterns.append(bucket)
'''
    if 'bucket["average_complexity"]' not in source:
        source, did = replace_once(source, aggregate_anchor, aggregate_insert, "pattern aggregate sort values")
        if did:
            changed.append("pattern aggregate sort values")

    return source, changed


def patch_explorer_qml(source: str) -> tuple[str, list[str]]:
    changed: list[str] = []

    property_anchor = '''        property int scopeIndex: 0
        property var selectedMatchPaths: []
'''
    property_insert = '''        property int scopeIndex: 0
        property var selectedMatchPaths: []
        property int patternSortIndex: 0
        property int matchSortIndex: 0
        property int matchLevelFilterIndex: 0
        property int matchDonKaFilterIndex: 0
        property int matchScopeFilterIndex: 0
'''
    if "property int matchSortIndex" not in source:
        source, did = replace_once(source, property_anchor, property_insert, "Explorer sort/filter state")
        if did:
            changed.append("Explorer sort/filter state")

    old_visible_patterns = '''        function visiblePatterns() {
            const all = indexData.patterns || []
            const query = patternSearchField.text.trim().toUpperCase()
            return all.filter(function(item) {
                const kindMatches = kindIndex === 2 || (kindIndex === 0 ? item.kind === "Triples" : item.kind === "Quads")
                const textMatches = !query || String(item.signature || "").toUpperCase().indexOf(query) >= 0
                return kindMatches && textMatches
            })
        }
'''
    new_visible_patterns = '''        function finiteMetric(row, key) {
            const raw = row ? row[key] : null
            if (raw === null || raw === undefined || raw === "")
                return null
            const value = Number(raw)
            return Number.isFinite(value) ? value : null
        }

        function compareMetric(a, b, key, descending) {
            const av = finiteMetric(a, key)
            const bv = finiteMetric(b, key)
            if (av === null) return bv === null ? 0 : 1
            if (bv === null) return -1
            return descending ? bv - av : av - bv
        }

        function visiblePatterns() {
            const all = indexData.patterns || []
            const query = patternSearchField.text.trim().toUpperCase()
            const rows = all.filter(function(item) {
                const kindMatches = kindIndex === 2 || (kindIndex === 0 ? item.kind === "Triples" : item.kind === "Quads")
                const textMatches = !query || String(item.signature || "").toUpperCase().indexOf(query) >= 0
                return kindMatches && textMatches
            })
            if (patternSortIndex === 1)
                rows.sort(function(a, b) { return compareMetric(a, b, "average_complexity", true) || Number(b.count || 0) - Number(a.count || 0) })
            else if (patternSortIndex === 2)
                rows.sort(function(a, b) { return compareMetric(a, b, "average_complexity", false) || Number(b.count || 0) - Number(a.count || 0) })
            else if (patternSortIndex === 3)
                rows.sort(function(a, b) { return compareMetric(a, b, "average_don_ratio", true) || Number(b.count || 0) - Number(a.count || 0) })
            else if (patternSortIndex === 4)
                rows.sort(function(a, b) { return compareMetric(a, b, "average_don_ratio", false) || Number(b.count || 0) - Number(a.count || 0) })
            return rows
        }

        function visibleMatches() {
            const pattern = selectedPattern()
            const charts = pattern && pattern.charts ? pattern.charts.slice(0) : []
            const query = matchSearchField.text.trim().toLowerCase()
            const rows = charts.filter(function(item) {
                const haystack = [item.title, item.artist, item.course, item.scope, item.source_path]
                    .map(function(value) { return String(value || "").toLowerCase() }).join(" ")
                if (query && haystack.indexOf(query) < 0)
                    return false

                const level = finiteMetric(item, "complexity")
                if (matchLevelFilterIndex > 0) {
                    if (level === null) return false
                    if (matchLevelFilterIndex === 1 && (level < 1 || level > 5)) return false
                    if (matchLevelFilterIndex === 2 && (level < 6 || level > 7)) return false
                    if (matchLevelFilterIndex === 3 && (level < 8 || level > 9)) return false
                    if (matchLevelFilterIndex === 4 && level < 10) return false
                }

                const donRatio = finiteMetric(item, "don_ratio")
                if (matchDonKaFilterIndex > 0) {
                    if (donRatio === null) return false
                    if (matchDonKaFilterIndex === 1 && donRatio < 0.60) return false
                    if (matchDonKaFilterIndex === 2 && (donRatio < 0.40 || donRatio > 0.60)) return false
                    if (matchDonKaFilterIndex === 3 && donRatio > 0.40) return false
                }

                const scope = String(item.scope || "").toUpperCase()
                if (matchScopeFilterIndex === 1 && scope.indexOf("NORMAL") < 0) return false
                if (matchScopeFilterIndex === 2 && scope.indexOf("EXPERT") < 0) return false
                if (matchScopeFilterIndex === 3 && scope.indexOf("MASTER") < 0) return false
                if (matchScopeFilterIndex === 4 && scope.indexOf("SHARED") < 0 && scope !== "FULL COURSE") return false
                return true
            })

            if (matchSortIndex === 0)
                rows.sort(function(a, b) { return Number(b.count || 0) - Number(a.count || 0) })
            else if (matchSortIndex === 1)
                rows.sort(function(a, b) { return compareMetric(a, b, "complexity", true) || Number(b.count || 0) - Number(a.count || 0) })
            else if (matchSortIndex === 2)
                rows.sort(function(a, b) { return compareMetric(a, b, "complexity", false) || Number(b.count || 0) - Number(a.count || 0) })
            else if (matchSortIndex === 3)
                rows.sort(function(a, b) { return compareMetric(a, b, "don_ratio", true) || Number(b.count || 0) - Number(a.count || 0) })
            else if (matchSortIndex === 4)
                rows.sort(function(a, b) { return compareMetric(a, b, "don_ratio", false) || Number(b.count || 0) - Number(a.count || 0) })
            return rows
        }
'''
    if "function visibleMatches()" not in source:
        source, did = replace_once(source, old_visible_patterns, new_visible_patterns, "Explorer sort/filter functions")
        if did:
            changed.append("Explorer sort/filter functions")

    old_visible_paths = '''        function visibleMatchPaths() {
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
'''
    new_visible_paths = '''        function visibleMatchPaths() {
            const charts = visibleMatches()
            const paths = []
            for (let i = 0; i < charts.length; i++) {
                const path = String(charts[i].source_path || "")
                if (path && paths.indexOf(path) < 0)
                    paths.push(path)
            }
            return paths
        }
'''
    if old_visible_paths in source:
        source, did = replace_once(source, old_visible_paths, new_visible_paths, "filtered match selection")
        if did:
            changed.append("filtered match selection")
    elif "const charts = visibleMatches()" not in source:
        raise RuntimeError("Could not verify the match-selection function after the filter edit.")

    left_list_anchor = '''                        ListView {
                            id: patternFinderList
'''
    left_sort_controls = '''                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            Text {
                                text: "ARRANGE BY"
                                color: hostWindow.textSecondary
                                font.bold: true
                                font.pixelSize: Math.round(10 * hostWindow.baseFontScale)
                            }
                            ComboBox {
                                id: patternSortCombo
                                Layout.fillWidth: true
                                Layout.preferredHeight: 32
                                font.pixelSize: Math.round(11 * hostWindow.baseFontScale)
                                model: ["MOST COMMON", "COMPLEXITY ↓", "COMPLEXITY ↑", "DON → KA", "KA → DON"]
                                currentIndex: patternFinderDialog.patternSortIndex
                                ToolTip.text: "Complexity sorting uses the TJA course level; charts without a level sort last."
                                ToolTip.visible: hovered
                                onActivated: function(index) { patternFinderDialog.patternSortIndex = index }
                            }
                        }
                        ListView {
                            id: patternFinderList
'''
    if "id: patternSortCombo" not in source:
        source, did = replace_once(source, left_list_anchor, left_sort_controls, "left signature arrange-by")
        if did:
            changed.append("left signature arrange-by")

    right_toolbar_anchor = '''                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 7
                            DnaFlatButton {
                                hostWindow: patternFinderDialog.hostWindow
                    text: "SELECT ALL"
'''
    right_filters = '''                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            TextField {
                                id: matchSearchField
                                Layout.fillWidth: true
                                Layout.minimumWidth: 80
                                Layout.preferredHeight: 32
                                placeholderText: "Filter songs, artist, course, path…"
                                color: hostWindow.textMain
                                selectionColor: hostWindow.taikoRed
                                selectedTextColor: "#FFFFFF"
                                font.pixelSize: Math.round(11 * hostWindow.baseFontScale)
                                padding: 8
                                selectByMouse: true
                                background: Rectangle { color: "#101010"; border.color: hostWindow.line; border.width: 1 }
                                onTextChanged: patternFinderDialog.clearMatchSelection()
                            }
                            ComboBox {
                                id: matchSortCombo
                                Layout.preferredWidth: 150
                                Layout.preferredHeight: 32
                                font.pixelSize: Math.round(10 * hostWindow.baseFontScale)
                                model: ["MATCHES ↓", "COMPLEXITY ↓", "COMPLEXITY ↑", "DON → KA", "KA → DON"]
                                currentIndex: patternFinderDialog.matchSortIndex
                                ToolTip.text: "Complexity sorting uses the TJA course level; charts without a level sort last."
                                ToolTip.visible: hovered
                                onActivated: function(index) { patternFinderDialog.matchSortIndex = index }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            ComboBox {
                                id: matchLevelFilterCombo
                                Layout.fillWidth: true
                                Layout.preferredWidth: 112
                                Layout.preferredHeight: 32
                                font.pixelSize: Math.round(10 * hostWindow.baseFontScale)
                                model: ["LEVEL: ANY", "LEVEL: 1–5", "LEVEL: 6–7", "LEVEL: 8–9", "LEVEL: 10+"]
                                currentIndex: patternFinderDialog.matchLevelFilterIndex
                                onActivated: function(index) { patternFinderDialog.matchLevelFilterIndex = index; patternFinderDialog.clearMatchSelection() }
                            }
                            ComboBox {
                                id: matchDonKaFilterCombo
                                Layout.fillWidth: true
                                Layout.preferredWidth: 145
                                Layout.preferredHeight: 32
                                font.pixelSize: Math.round(10 * hostWindow.baseFontScale)
                                model: ["DON/KA: ANY", "DON-HEAVY", "BALANCED", "KA-HEAVY"]
                                currentIndex: patternFinderDialog.matchDonKaFilterIndex
                                onActivated: function(index) { patternFinderDialog.matchDonKaFilterIndex = index; patternFinderDialog.clearMatchSelection() }
                            }
                            ComboBox {
                                id: matchScopeFilterCombo
                                Layout.fillWidth: true
                                Layout.preferredWidth: 132
                                Layout.preferredHeight: 32
                                font.pixelSize: Math.round(10 * hostWindow.baseFontScale)
                                model: ["BRANCH: ALL", "NORMAL", "EXPERT", "MASTER", "SHARED"]
                                currentIndex: patternFinderDialog.matchScopeFilterIndex
                                onActivated: function(index) { patternFinderDialog.matchScopeFilterIndex = index; patternFinderDialog.clearMatchSelection() }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 7
                            DnaFlatButton {
                                hostWindow: patternFinderDialog.hostWindow
                    text: "SELECT ALL"
'''
    if "id: matchDonKaFilterCombo" not in source:
        source, did = replace_once(source, right_toolbar_anchor, right_filters, "right chart filters and arrange-by")
        if did:
            changed.append("right chart filters and arrange-by")

    count_anchor = 'text: patternFinderDialog.selectedPattern() ? String(patternFinderDialog.selectedPattern().charts.length) + " MATCHES" : "0 MATCHES"'
    count_replacement = 'text: patternFinderDialog.selectedPattern() ? String(patternFinderDialog.visibleMatches().length) + " / " + String(patternFinderDialog.selectedPattern().charts.length) + " MATCHES" : "0 MATCHES"'
    if count_anchor in source:
        source, did = replace_once(source, count_anchor, count_replacement, "visible match count")
        if did:
            changed.append("visible match count")

    list_model_anchor = 'model: patternFinderDialog.selectedPattern() ? patternFinderDialog.selectedPattern().charts : []'
    if list_model_anchor in source:
        source, did = replace_once(source, list_model_anchor, 'model: patternFinderDialog.visibleMatches()', "filtered result list")
        if did:
            changed.append("filtered result list")

    empty_anchor = '''                            visible: patternFinderDialog.selectedPattern() !== null && patternFinderDialog.selectedPattern().charts.length === 0
                            text: "No chart-path matches are available for this signature."
'''
    empty_replacement = '''                            visible: patternFinderDialog.selectedPattern() !== null && patternFinderDialog.visibleMatches().length === 0
                            text: "No chart matches these filters. Try widening the level, Don/Ka, or branch filters."
'''
    if empty_anchor in source:
        source, did = replace_once(source, empty_anchor, empty_replacement, "filtered-results empty state")
        if did:
            changed.append("filtered-results empty state")

    left_metric_anchor = '''                                        Text {
                                            text: modelData.chart_count + " charts"
                                            color: hostWindow.textSecondary
                                            font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                                            horizontalAlignment: Text.AlignRight
                                        }
'''
    left_metric_replacement = '''                                        Text {
                                            text: modelData.chart_count + " charts · LV "
                                                  + (modelData.average_complexity === null || modelData.average_complexity === undefined ? "—" : Number(modelData.average_complexity).toFixed(1))
                                                  + " · D "
                                                  + (modelData.average_don_ratio === null || modelData.average_don_ratio === undefined ? "—" : Math.round(Number(modelData.average_don_ratio) * 100) + "%")
                                            color: hostWindow.textSecondary
                                            font.pixelSize: Math.round(10 * hostWindow.baseFontScale)
                                            horizontalAlignment: Text.AlignRight
                                        }
'''
    if "modelData.average_don_ratio" not in source:
        source, did = replace_once(source, left_metric_anchor, left_metric_replacement, "signature complexity and Don/Ka summary")
        if did:
            changed.append("signature complexity and Don/Ka summary")

    chart_metric_anchor = '''                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        text: modelData.source_path
'''
    chart_metric_replacement = '''                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        text: "LEVEL " + (modelData.complexity === null || modelData.complexity === undefined ? "—" : Number(modelData.complexity).toFixed(1))
                                              + "  ·  DON " + (modelData.don_ratio === null || modelData.don_ratio === undefined ? "—" : Math.round(Number(modelData.don_ratio) * 100) + "%")
                                              + "  ·  AVG " + (modelData.average_nps === null || modelData.average_nps === undefined ? "—" : Number(modelData.average_nps).toFixed(2) + " NPS")
                                        color: hostWindow.textSecondary
                                        font.pixelSize: Math.round(11 * hostWindow.baseFontScale)
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        text: modelData.source_path
'''
    if '"LEVEL " + (modelData.complexity' not in source:
        source, did = replace_once(source, chart_metric_anchor, chart_metric_replacement, "per-chart complexity, Don/Ka and NPS summary")
        if did:
            changed.append("per-chart complexity, Don/Ka and NPS summary")

    return source, changed


def patch_main_qml(source: str) -> tuple[str, list[str]]:
    changed: list[str] = []
    anchor = '''                                    TapHandler {
                                        acceptedButtons: Qt.LeftButton
                                        acceptedModifiers: Qt.ControlModifier
                                        onTapped: bridge.toggleSongSelected(model.identity)
                                    }
'''
    insert = '''                                    TapHandler {
                                        acceptedButtons: Qt.LeftButton
                                        acceptedDevices: PointerDevice.Mouse
                                        gesturePolicy: TapHandler.DragThreshold
                                        onDoubleTapped: bridge.analyzeChart(model.identity)
                                    }
                                    TapHandler {
                                        acceptedButtons: Qt.LeftButton
                                        acceptedModifiers: Qt.ControlModifier
                                        onTapped: bridge.toggleSongSelected(model.identity)
                                    }
'''
    if "onDoubleTapped: bridge.analyzeChart(model.identity)" not in source:
        source, did = replace_once(source, anchor, insert, "song-card double-click DNA action")
        if did:
            changed.append("song-card double-click DNA action")
    return source, changed


def test_file_content() -> str:
    return '''from __future__ import annotations

import unittest
from pathlib import Path

from tja_playlister_pattern_finder import build_pattern_finder_index


ROOT = Path(__file__).resolve().parents[1]


class DnaExplorerControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.explorer = (ROOT / "qml" / "PatternFinderWindow.qml").read_text(encoding="utf-8")
        cls.main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        cls.index_source = (ROOT / "tja_playlister_pattern_finder.py").read_text(encoding="utf-8")

    def test_chart_index_exposes_level_don_ka_and_density_metrics(self):
        metric = {
            "notes": {"total_hits": 100, "don_ratio": 0.68, "ka_ratio": 0.32},
            "density": {"average_nps": 4.25},
            "streams": {
                "triple_patterns": {"DKD": 2}, "quad_patterns": {},
                "triple_occurrences": [], "quad_occurrences": [],
            },
        }
        result = {
            "source_path": "Pack/Chart.tja", "cached": False, "error": "",
            "analysis": {
                "metadata": {"title": "Chart", "artist_candidate": "Artist"},
                "courses": [{"course": "Oni", "level": 9, "common": metric, "branch_sections": []}],
            },
        }
        index = build_pattern_finder_index([result])
        match = index["patterns"][0]["charts"][0]
        self.assertEqual(match["complexity"], 9)
        self.assertEqual(match["don_ratio"], 0.68)
        self.assertEqual(match["average_nps"], 4.25)
        self.assertEqual(match["total_hits"], 100)
        self.assertEqual(index["patterns"][0]["average_complexity"], 9)
        self.assertEqual(index["patterns"][0]["average_don_ratio"], 0.68)

    def test_explorer_has_arrange_by_controls_for_both_panels(self):
        self.assertIn("id: patternSortCombo", self.explorer)
        self.assertIn("id: matchSortCombo", self.explorer)
        self.assertIn('"COMPLEXITY ↓", "COMPLEXITY ↑", "DON → KA", "KA → DON"', self.explorer)
        self.assertIn("average_complexity", self.explorer)
        self.assertIn("average_don_ratio", self.explorer)
        self.assertIn("modelData.average_complexity", self.explorer)

    def test_right_panel_can_filter_by_search_level_don_ka_and_branch(self):
        for marker in ("id: matchSearchField", "id: matchLevelFilterCombo", "id: matchDonKaFilterCombo", "id: matchScopeFilterCombo", "function visibleMatches()"):
            self.assertIn(marker, self.explorer)
        self.assertIn("model: patternFinderDialog.visibleMatches()", self.explorer)
        self.assertIn('"LEVEL " + (modelData.complexity', self.explorer)

    def test_catalog_song_card_double_click_opens_dna_profile(self):
        self.assertIn("onDoubleTapped: bridge.analyzeChart(model.identity)", self.main)


if __name__ == "__main__":
    unittest.main()
'''


def apply_patch(root: Path) -> None:
    targets = [
        "tja_playlister_pattern_finder.py",
        "qml/PatternFinderWindow.qml",
        "qml/Main.qml",
    ]
    for item in targets:
        if not (root / item).is_file():
            raise RuntimeError(f"Required project file is missing: {item}")

    index_path = root / "tja_playlister_pattern_finder.py"
    explorer_path = root / "qml" / "PatternFinderWindow.qml"
    main_path = root / "qml" / "Main.qml"

    index_original = index_path.read_text(encoding="utf-8")
    explorer_original = explorer_path.read_text(encoding="utf-8")
    main_original = main_path.read_text(encoding="utf-8")

    index_new, index_changes = patch_pattern_index(index_original)
    explorer_new, explorer_changes = patch_explorer_qml(explorer_original)
    main_new, main_changes = patch_main_qml(main_original)

    todo_relative = "TODO.md"
    todo_path = root / todo_relative
    todo_original = todo_path.read_text(encoding="utf-8") if todo_path.is_file() else None
    todo_new = todo_original
    if todo_original is not None:
        todo_pending = "- Redesign sorting, filtering, grouping, and result navigation for larger playlists."
        todo_completed = (
            "- [x] Add DNA Explorer arrange-by controls for chart-level complexity and Don/Ka ratio, "
            "plus level/Don-Ka/branch filters and song-card double-click DNA Profile access.\n"
            "- [ ] Before stamina analysis, distinguish genuinely faster-than-beat note streams using "
            "actual TJA note positions/subdivisions and the active BPM/tempo timeline; do not classify "
            "ordinary quarter-note beats as streams.\n"
            "- Continue redesigning grouping and result navigation for larger playlists."
        )
        if todo_pending in todo_original:
            todo_new = todo_original.replace(todo_pending, todo_completed, 1)

    test_relative = "tests/test_tja_playlister_dna_explorer_controls.py"
    test_path = root / test_relative
    if test_path.exists():
        test_existing = test_path.read_text(encoding="utf-8")
        if test_existing != test_file_content():
            raise RuntimeError(f"{test_relative} already exists with different content; refusing to overwrite it.")
    else:
        test_existing = None

    # Verify Python source syntax before creating backups or modifying files.
    ast.parse(index_new, filename=str(index_path))

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_root = root / ".patch_backups" / PATCH_NAME / stamp
    changed_files: list[str] = []
    if index_original != index_new:
        write_with_backup(root, "tja_playlister_pattern_finder.py", index_new, backup_root)
        changed_files.append("tja_playlister_pattern_finder.py")
    if explorer_original != explorer_new:
        write_with_backup(root, "qml/PatternFinderWindow.qml", explorer_new, backup_root)
        changed_files.append("qml/PatternFinderWindow.qml")
    if main_original != main_new:
        write_with_backup(root, "qml/Main.qml", main_new, backup_root)
        changed_files.append("qml/Main.qml")
    if test_existing is None:
        test_path.parent.mkdir(parents=True, exist_ok=True)
        test_path.write_text(test_file_content(), encoding="utf-8", newline="\n")
        changed_files.append(test_relative)
    if todo_original is not None and todo_new != todo_original:
        write_with_backup(root, todo_relative, todo_new, backup_root)
        changed_files.append(todo_relative)

    # Final syntax guard after writes; backups make rollback straightforward.
    ast.parse(index_path.read_text(encoding="utf-8"), filename=str(index_path))

    print("DNA Explorer Arrange/Filter + Double-Click patch applied.")
    print(f"  Pattern-index metrics: {'yes' if index_changes else 'already present'}")
    print(f"  Left signature arrange-by: {'yes' if 'left signature arrange-by' in explorer_changes else 'already present'}")
    print(f"  Right chart arrange/filter controls: {'yes' if 'right chart filters and arrange-by' in explorer_changes else 'already present'}")
    print(f"  Song-card double-click DNA action: {'yes' if main_changes else 'already present'}")
    print(f"  Regression tests: {'added' if test_existing is None else 'already present'}")
    if changed_files:
        print("  Changed files: " + ", ".join(changed_files))
        print(f"  Backups: {backup_root}")
    else:
        print("  No file changes were necessary.")
    print("Run: .\\.venv\\Scripts\\python.exe .\\Run_TJAPlaylister_Tests.py")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.project_root.expanduser().resolve()
    try:
        apply_patch(root)
    except (OSError, RuntimeError, SyntaxError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        print("No files were changed." if not (root / ".patch_backups" / PATCH_NAME).exists() else "Check the timestamped backups before retrying.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
