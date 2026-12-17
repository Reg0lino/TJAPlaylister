#!/usr/bin/env python3
"""Improve CHART DNA Pattern Finder layout, responsiveness, and typography."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
QML = ROOT / "qml" / "Main.qml"
SCOPE_TEST = ROOT / "tests" / "test_tja_playlister_pattern_finder_scope_ui_contract.py"
NEW_TEST = ROOT / "tests" / "test_tja_playlister_pattern_finder_layout_ui_contract.py"
MARKER = "SPRINT8_PATTERN_FINDER_LAYOUT_VERSION = 1"


class PatchError(RuntimeError):
    pass


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise PatchError(f"Expected exactly one {label} anchor, found {count}.")
    return source.replace(old, new, 1)


def replace_section(source: str, start: str, end: str, replacement: str, label: str) -> str:
    if source.count(start) != 1:
        raise PatchError(f"Expected exactly one start anchor for {label}, found {source.count(start)}.")
    start_at = source.find(start)
    end_at = source.find(end, start_at + len(start))
    if end_at < 0:
        raise PatchError(f"Could not find the end anchor for {label}.")
    return source[:start_at] + replacement + source[end_at:]


def write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    try:
        temp.write_text(content, encoding="utf-8", newline="")
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


NEW_PATTERN_PANELS = r'''            ColumnLayout {
                id: patternFinderBody
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                spacing: 12

                Rectangle {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.preferredHeight: 190
                    color: "#090909"
                    border.color: window.line
                    border.width: 1
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 12
                        spacing: 8
                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                Layout.fillWidth: true
                                text: "PATTERN SIGNATURES"
                                color: window.taikoYellow
                                font.bold: true
                                font.pixelSize: Math.round(14 * window.baseFontScale)
                                font.letterSpacing: 0.6
                            }
                            Text {
                                text: patternFinderDialog.visiblePatterns().length.toLocaleString(Qt.locale(), 'f', 0) + " FOUND"
                                color: window.muted
                                font.pixelSize: Math.round(12 * window.baseFontScale)
                            }
                        }
                        ListView {
                            id: patternFinderList
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            Layout.minimumHeight: 110
                            clip: true
                            spacing: 5
                            model: patternFinderDialog.visiblePatterns()
                            delegate: Rectangle {
                                width: patternFinderList.width
                                height: 54
                                color: patternFinderDialog.patternKey(modelData) === patternFinderDialog.selectedPatternKey ? "#292217" : "#141414"
                                border.color: patternFinderDialog.patternKey(modelData) === patternFinderDialog.selectedPatternKey ? window.taikoYellow : window.line
                                border.width: 1
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 12
                                    anchors.rightMargin: 12
                                    spacing: 12
                                    Text {
                                        text: modelData.kind === "Triples" ? "TRI" : "QUAD"
                                        color: window.muted
                                        font.bold: true
                                        font.pixelSize: Math.round(11 * window.baseFontScale)
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        text: modelData.signature
                                        color: window.textMain
                                        font.bold: true
                                        font.pixelSize: Math.round(16 * window.baseFontScale)
                                        elide: Text.ElideRight
                                    }
                                    Column {
                                        spacing: 2
                                        Text {
                                            text: "× " + Number(modelData.count || 0).toLocaleString(Qt.locale(), 'f', 0)
                                            color: window.taikoYellow
                                            font.bold: true
                                            font.pixelSize: Math.round(13 * window.baseFontScale)
                                            horizontalAlignment: Text.AlignRight
                                        }
                                        Text {
                                            text: modelData.chart_count + " charts"
                                            color: window.muted
                                            font.pixelSize: Math.round(11 * window.baseFontScale)
                                            horizontalAlignment: Text.AlignRight
                                        }
                                    }
                                }
                                TapHandler {
                                    acceptedButtons: Qt.LeftButton
                                    onTapped: patternFinderDialog.setSelectedPattern(patternFinderDialog.patternKey(modelData))
                                }
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: patternFinderDialog.visiblePatterns().length === 0
                            text: bridge.patternFinderBusy ? "Building the pattern index…" : "No signatures match this filter. Choose a scan scope and run analysis."
                            color: window.muted
                            wrapMode: Text.WordWrap
                            font.pixelSize: Math.round(12 * window.baseFontScale)
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.preferredHeight: 430
                    color: "#090909"
                    border.color: window.line
                    border.width: 1
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 12
                        spacing: 9
                        Text {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            text: patternFinderDialog.selectedPattern()
                                  ? patternFinderDialog.selectedPattern().kind.toUpperCase() + "  ·  " + patternFinderDialog.selectedPattern().signature
                                  : "SELECT A PATTERN"
                            color: window.taikoYellow
                            font.bold: true
                            font.pixelSize: Math.round(17 * window.baseFontScale)
                            elide: Text.ElideRight
                        }
                        Text {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            visible: patternFinderDialog.selectedPattern() !== null
                            text: patternFinderDialog.selectedPattern()
                                  ? Number(patternFinderDialog.selectedPattern().count || 0).toLocaleString(Qt.locale(), 'f', 0) + " total occurrences across "
                                    + patternFinderDialog.selectedPattern().chart_count + " physical chart file(s) · "
                                    + patternFinderDialog.selectedPattern().match_count + " course/path match(es)"
                                  : "Choose a signature above to inspect its matching charts."
                            color: window.textSecondary
                            font.pixelSize: Math.round(13 * window.baseFontScale)
                            wrapMode: Text.WordWrap
                        }
                        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: window.line }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            Text {
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                text: "MATCHING CHART PATHS · " + patternFinderDialog.visibleMatchPaths().length
                                color: window.taikoYellow
                                font.bold: true
                                font.pixelSize: Math.round(13 * window.baseFontScale)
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
                        ListView {
                            id: patternMatchesList
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            Layout.minimumHeight: 250
                            clip: true
                            spacing: 7
                            model: patternFinderDialog.selectedPattern() ? patternFinderDialog.selectedPattern().charts : []
                            delegate: Rectangle {
                                width: patternMatchesList.width
                                height: matchColumn.implicitHeight + 22
                                color: patternFinderDialog.isMatchSelected(modelData.source_path) ? "#211c10" : "#151515"
                                border.color: patternFinderDialog.isMatchSelected(modelData.source_path) ? window.taikoYellow : window.line
                                border.width: 1
                                ColumnLayout {
                                    id: matchColumn
                                    anchors.fill: parent
                                    anchors.margins: 11
                                    spacing: 5
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Text {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 0
                                            text: modelData.title + (modelData.artist ? "  ·  " + modelData.artist : "")
                                            color: window.textBright
                                            font.bold: true
                                            font.pixelSize: Math.round(14 * window.baseFontScale)
                                            elide: Text.ElideRight
                                        }
                                        Text {
                                            text: "× " + Number(modelData.count || 0).toLocaleString(Qt.locale(), 'f', 0)
                                            color: window.taikoYellow
                                            font.bold: true
                                            font.pixelSize: Math.round(13 * window.baseFontScale)
                                        }
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        text: String(modelData.course || "Unknown") + (modelData.level === null || modelData.level === undefined ? "" : "  LV " + modelData.level)
                                              + "  ·  " + modelData.scope
                                        color: window.textSecondary
                                        font.pixelSize: Math.round(12 * window.baseFontScale)
                                        wrapMode: Text.WordWrap
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        text: modelData.source_path
                                        color: window.muted
                                        font.pixelSize: Math.round(11 * window.baseFontScale)
                                        wrapMode: Text.WrapAnywhere
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Text {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 0
                                            text: "SAMPLE POSITIONS  " + (modelData.sample_occurrences || []).map(function(item) {
                                                return "M" + item.start_measure + " · S" + item.start_slot
                                            }).join("   ")
                                            color: window.textSecondary
                                            font.pixelSize: Math.round(11 * window.baseFontScale)
                                            wrapMode: Text.WordWrap
                                        }
                                        FlatButton {
                                            text: patternFinderDialog.isMatchSelected(modelData.source_path) ? "SELECTED" : "SELECT"
                                            accent: window.taikoYellow
                                            quiet: true
                                            onClicked: patternFinderDialog.toggleMatch(modelData.source_path)
                                        }
                                        FlatButton {
                                            text: "OPEN FOLDER"
                                            accent: window.blue
                                            quiet: true
                                            onClicked: bridge.openPatternChartFolder(modelData.source_path)
                                        }
                                    }
                                }
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: patternFinderDialog.selectedPattern() !== null && patternFinderDialog.selectedPattern().charts.length === 0
                            text: "No chart-path matches are available for this signature."
                            color: window.muted
                            font.pixelSize: Math.round(12 * window.baseFontScale)
                        }
                    }
                }
            }
'''

NEW_TEST_SOURCE = '''from __future__ import annotations

import unittest
from pathlib import Path


class PatternFinderLayoutUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qml = (root / "qml" / "Main.qml").read_text(encoding="utf-8")

    def test_pattern_finder_uses_safe_responsive_window_margins(self):
        self.assertIn("width: Math.min(1240, window.width - 96)", self.qml)
        self.assertIn("height: Math.min(900, window.height - 48)", self.qml)
        self.assertIn("padding: 14", self.qml)

    def test_pattern_finder_disables_horizontal_scrolling(self):
        start = self.qml.index("id: patternFinderScroll")
        end = self.qml.index("id: patternFinderBody", start)
        scroll_block = self.qml[start:end]
        self.assertIn("ScrollBar.horizontal.policy: ScrollBar.AlwaysOff", scroll_block)
        self.assertIn("contentWidth: availableWidth", scroll_block)

    def test_pattern_panels_stack_vertically_at_full_width(self):
        start = self.qml.index("id: patternFinderBody")
        end = self.qml.index('text: "Only the chosen scope is analyzed.', start)
        body = self.qml[start:end]
        self.assertIn("ColumnLayout {", body)
        self.assertIn('text: "PATTERN SIGNATURES"', body)
        self.assertIn('text: "MATCHING CHART PATHS · "', body)
        self.assertNotIn("Layout.minimumWidth: 250", body)
        self.assertNotIn("Layout.preferredWidth: 315", body)

    def test_pattern_finder_typography_is_zoom_aware_and_readable(self):
        start = self.qml.index("id: patternFinderBody")
        end = self.qml.index('text: "Only the chosen scope is analyzed.', start)
        body = self.qml[start:end]
        for size in ("14", "13", "12", "11"):
            self.assertIn(f"Math.round({size} * window.baseFontScale)", body)

    def test_existing_pattern_search_and_playlist_actions_are_preserved(self):
        self.assertIn('model: ["TRIPLES", "QUADS", "ALL"]', self.qml)
        self.assertIn("bridge.runPatternFinder(patternFinderDialog.scopeCode())", self.qml)
        self.assertIn("bridge.addPatternFinderMatches(JSON.stringify(patternFinderDialog.selectedMatchPaths))", self.qml)
        self.assertIn("bridge.openPatternChartFolder(modelData.source_path)", self.qml)


if __name__ == "__main__":
    unittest.main()
'''


def patch_qml(source: str) -> str:
    if MARKER in source:
        return source

    source = replace_once(
        source,
        '        width: Math.min(1050, window.width - 36)\n'
        '        height: Math.min(660, window.height - 64)\n'
        '        padding: 8\n',
        '        width: Math.min(1240, window.width - 96)\n'
        '        height: Math.min(900, window.height - 48)\n'
        '        padding: 14\n'
        f'        // {MARKER}\n',
        "responsive Pattern Finder dialog dimensions",
    )
    source = replace_once(
        source,
        '            ScrollBar.vertical.policy: ScrollBar.AsNeeded\n\n'
        '            ColumnLayout {\n'
        '                width: patternFinderScroll.availableWidth\n'
        '                spacing: 9\n',
        '            ScrollBar.vertical.policy: ScrollBar.AsNeeded\n'
        '            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff\n\n'
        '            ColumnLayout {\n'
        '                width: patternFinderScroll.availableWidth\n'
        '                spacing: 14\n',
        "Pattern Finder scroll and root layout",
    )
    source = replace_once(
        source,
        '                    font.pixelSize: 13\n                    font.bold: true\n                    font.letterSpacing: 1\n',
        '                    font.pixelSize: Math.round(16 * window.baseFontScale)\n'
        '                    font.bold: true\n'
        '                    font.letterSpacing: 1\n',
        "Pattern Finder main heading typography",
    )
    source = replace_once(
        source,
        '                    enabled: !bridge.patternFinderBusy && !bridge.chartAnalysisBusy && !bridge.isBusy && patternFinderDialog.scopeHasTracks()\n',
        '                    Layout.preferredHeight: 42\n'
        '                    enabled: !bridge.patternFinderBusy && !bridge.chartAnalysisBusy && !bridge.isBusy && patternFinderDialog.scopeHasTracks()\n',
        "Pattern Finder analysis button height",
    )
    source = replace_once(
        source,
        '                Text { text: "SCAN SCOPE"; color: window.taikoYellow; font.bold: true; font.pixelSize: 10 }\n',
        '                Text { text: "SCAN SCOPE"; color: window.taikoYellow; font.bold: true; font.pixelSize: Math.round(13 * window.baseFontScale) }\n',
        "Pattern Finder scope label typography",
    )
    source = replace_once(
        source,
        '                    Layout.fillWidth: true\n                    model: [\n'
        '                        "SELECTED PLAYLIST TRACKS · " + bridge.playlistSelectedCount,\n',
        '                    Layout.fillWidth: true\n'
        '                    Layout.minimumWidth: 0\n'
        '                    Layout.preferredHeight: 42\n'
        '                    font.pixelSize: Math.round(13 * window.baseFontScale)\n'
        '                    model: [\n'
        '                        "SELECTED PLAYLIST TRACKS · " + bridge.playlistSelectedCount,\n',
        "Pattern Finder scope dropdown typography and sizing",
    )
    source = replace_once(
        source,
        '                    font.pixelSize: 9\n                    font.bold: true\n                }\n            }\n\n            Rectangle {\n',
        '                    font.pixelSize: Math.round(11 * window.baseFontScale)\n'
        '                    font.bold: true\n'
        '                }\n'
        '            }\n\n'
        '            Rectangle {\n',
        "Pattern Finder scope mode typography",
    )
    source = replace_once(
        source,
        '                font.pixelSize: 10\n                wrapMode: Text.WordWrap\n            }\n'
        '            Text {\n'
        '                Layout.fillWidth: true\n'
        '                visible: bridge.patternFinderError.length > 0\n',
        '                font.pixelSize: Math.round(12 * window.baseFontScale)\n'
        '                wrapMode: Text.WordWrap\n'
        '            }\n'
        '            Text {\n'
        '                Layout.fillWidth: true\n'
        '                visible: bridge.patternFinderError.length > 0\n',
        "Pattern Finder status typography",
    )
    source = replace_once(
        source,
        '                color: window.taikoRed\n'
        '                font.pixelSize: 10\n'
        '                wrapMode: Text.WordWrap\n'
        '            }\n\n'
        '            RowLayout {\n'
        '                Layout.fillWidth: true\n'
        '                spacing: 8\n'
        '                ComboBox {\n'
        '                    Layout.preferredWidth: 150\n',
        '                color: window.taikoRed\n'
        '                font.pixelSize: Math.round(12 * window.baseFontScale)\n'
        '                wrapMode: Text.WordWrap\n'
        '            }\n\n'
        '            RowLayout {\n'
        '                Layout.fillWidth: true\n'
        '                spacing: 10\n'
        '                ComboBox {\n'
        '                    Layout.preferredWidth: 170\n'
        '                    Layout.preferredHeight: 42\n'
        '                    font.pixelSize: Math.round(13 * window.baseFontScale)\n',
        "Pattern Finder error and filter controls typography",
    )
    source = replace_once(
        source,
        '                    font.pixelSize: 12\n                    padding: 9\n',
        '                    font.pixelSize: Math.round(14 * window.baseFontScale)\n'
        '                    padding: 12\n'
        '                    Layout.preferredHeight: 42\n',
        "Pattern Finder signature search typography",
    )

    start = '            RowLayout {\n'
    start += '                Layout.fillWidth: true\n'
    start += '                Layout.preferredHeight: Math.min(360, Math.max(240, window.height * 0.43))\n'
    end = '            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: window.line }\n'
    source = replace_section(source, start, end, NEW_PATTERN_PANELS, "stacked Pattern Finder panels")

    source = replace_once(
        source,
        '                    text: "Only the chosen scope is analyzed. Playlist/catalog selections do not change playlist order; focused density profiles never overwrite saved library cut-offs."\n                    color: window.muted\n                    font.pixelSize: 9\n',
        '                    text: "Only the chosen scope is analyzed. Playlist/catalog selections do not change playlist order; focused density profiles never overwrite saved library cut-offs."\n                    color: window.muted\n                    font.pixelSize: Math.round(11 * window.baseFontScale)\n',
        "Pattern Finder footer typography",
    )
    return source


def patch_scope_contract_test(path: Path) -> None:
    if not path.is_file():
        return
    source = path.read_text(encoding="utf-8")
    width_pairs = (
        ('self.assertIn("width: Math.min(1050, window.width - 36)", self.qml)',
         'self.assertIn("width: Math.min(1240, window.width - 96)", self.qml)'),
        ("self.assertIn('width: Math.min(1050, window.width - 36)', self.qml)",
         "self.assertIn('width: Math.min(1240, window.width - 96)', self.qml)"),
    )
    height_pairs = (
        ('self.assertIn("height: Math.min(660, window.height - 64)", self.qml)',
         'self.assertIn("height: Math.min(900, window.height - 48)", self.qml)'),
        ("self.assertIn('height: Math.min(660, window.height - 64)', self.qml)",
         "self.assertIn('height: Math.min(900, window.height - 48)', self.qml)"),
    )
    for old, new in (*width_pairs, *height_pairs):
        if old in source:
            source = replace_once(source, old, new, "legacy Pattern Finder size contract")
    write_atomic(path, source)


def main() -> int:
    if not QML.is_file():
        print("ERROR: Extract this ZIP into the TJAPlaylister project root.")
        return 1
    try:
        source = QML.read_text(encoding="utf-8")
        updated = patch_qml(source)
        if updated != source:
            write_atomic(QML, updated)
        patch_scope_contract_test(SCOPE_TEST)
        if not NEW_TEST.exists():
            write_atomic(NEW_TEST, NEW_TEST_SOURCE)
    except (OSError, UnicodeError, PatchError) as exc:
        print(f"ERROR: {exc}")
        print("No additional files were changed after the reported error.")
        return 1

    print("Applied Pattern Finder UI Fix 1.")
    print("The signature and matching-chart panels now stack at full width.")
    print("Dialog margins are responsive, horizontal overflow is disabled, and text scales with UI zoom.")
    print("Scan scopes, triples/quads filters, selection, and playlist actions are unchanged.")
    print("Added focused Pattern Finder layout contract tests.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
