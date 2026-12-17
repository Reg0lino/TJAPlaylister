from __future__ import annotations

import unittest
from pathlib import Path


class PatternFinderLayoutUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qml = (root / "qml" / "Main.qml").read_text(encoding="utf-8")
        start = cls.qml.index("// CHART_DNA_UI_REDESIGN_VERSION = 1")
        end = cls.qml.index('id: patternFinderCloseConfirm', start)
        cls.dialog = cls.qml[start:end]

    def test_pattern_finder_uses_fixed_responsive_dialog_without_native_title_header(self):
        self.assertIn('title: ""', self.dialog)
        self.assertIn("width: Math.min(1320, window.width - 80)", self.dialog)
        self.assertIn("height: Math.min(820, window.height - 90)", self.dialog)
        self.assertIn("contentItem: ColumnLayout", self.dialog)
        self.assertNotIn("contentItem: ScrollView", self.dialog)
        self.assertNotIn("patternFinderScroll", self.dialog)

    def test_two_work_areas_are_side_by_side_and_scroll_independently(self):
        self.assertIn("RowLayout {\n                id: patternFinderBody", self.dialog)
        self.assertIn("id: patternFinderList", self.dialog)
        self.assertIn("id: patternMatchesList", self.dialog)
        self.assertEqual(self.dialog.count("ScrollBar.vertical: ScrollBar"), 2)
        self.assertNotIn("ScrollView {", self.dialog)

    def test_header_and_footer_remain_fixed_and_readable(self):
        self.assertIn('text: "PATTERN FINDER"', self.dialog)
        self.assertIn('text: "DONE"', self.dialog)
        self.assertIn("Focused scans never overwrite", self.dialog)
        self.assertIn("Math.round(13 * window.baseFontScale)", self.dialog)
        self.assertIn("Math.round(17 * window.baseFontScale)", self.dialog)

    def test_running_scan_close_routes_through_confirmation(self):
        self.assertIn("closePolicy: Popup.NoAutoClose", self.dialog)
        self.assertIn("function requestClose()", self.dialog)
        self.assertIn("patternFinderCloseConfirm.open()", self.dialog)
        self.assertIn("Overlay.modal: Rectangle", self.dialog)
        self.assertIn("patternFinderDialog.requestClose()", self.dialog)

    def test_existing_analysis_search_and_playlist_actions_are_preserved(self):
        self.assertIn('model: ["TRIPLES", "QUADS", "ALL"]', self.dialog)
        self.assertIn("bridge.runPatternFinder(patternFinderDialog.scopeCode())", self.dialog)
        self.assertIn("bridge.addPatternFinderMatches(JSON.stringify(patternFinderDialog.selectedMatchPaths))", self.dialog)
        self.assertIn("bridge.openPatternChartFolder(modelData.source_path)", self.dialog)
        self.assertIn("patternFinderDialog.selectAllVisibleMatches()", self.dialog)


if __name__ == "__main__":
    unittest.main()
