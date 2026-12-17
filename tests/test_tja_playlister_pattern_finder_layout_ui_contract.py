from __future__ import annotations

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


    def test_pattern_finder_has_only_one_matching_chart_panel(self):
        start = self.qml.index("// SPRINT8_PATTERN_FINDER_LAYOUT_VERSION = 1")
        end = self.qml.index("onOpened: { chooseDefaultScope(); refreshData() }", start)
        dialog_body = self.qml[start:end]
        self.assertEqual(dialog_body.count('text: "MATCHING CHART PATHS · "'), 1)
        self.assertNotIn("height: matchColumn.implicitHeight + 16", dialog_body)

if __name__ == "__main__":
    unittest.main()
