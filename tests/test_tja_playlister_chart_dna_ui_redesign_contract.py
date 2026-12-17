from __future__ import annotations

import unittest
from pathlib import Path


class ChartDnaUiRedesignContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.main = (root / "qml" / "Main.qml").read_text(encoding="utf-8")
        cls.qml = (root / "qml" / "ChartDnaWindow.qml").read_text(encoding="utf-8")
        cls.pattern = (root / "qml" / "PatternFinderWindow.qml").read_text(encoding="utf-8")

    def test_catalog_cards_have_explicit_dna_action(self):
        self.assertIn('text: "DNA"', self.main)
        self.assertIn("onClicked: bridge.analyzeChart(model.identity)", self.main)

    def test_single_song_report_is_text_first_and_has_one_internal_scroll_region(self):
        dialog = self.qml
        self.assertIn('text: "CHART DNA"', dialog)
        self.assertIn("id: chartAnalysisDetailsScroll", dialog)
        self.assertEqual(dialog.count("ScrollView {"), 1)
        self.assertNotIn("GridLayout {", dialog)
        self.assertIn("font.pixelSize: Math.round(14 * hostWindow.baseFontScale)", dialog)
        self.assertIn("PATTERN OCCURRENCES", dialog)
        self.assertIn("MECHANICS & TIMING", dialog)

    def test_single_song_report_keeps_course_branch_and_occurrence_details(self):
        for field in ("buildScopeChoices()", "chartAnalysisBranchScopeCombo", "branch_sections", "intervals_beats", "intervals_seconds", "contextText(modelData)"):
            self.assertIn(field, self.qml)

    def test_running_single_song_analysis_has_close_confirmation(self):
        dialog = self.qml
        self.assertIn("onClosing: function(closeEvent)", dialog)
        self.assertIn("function requestClose()", dialog)
        self.assertIn("chartAnalysisCloseConfirm.open()", dialog)
        self.assertIn("closeEvent.accepted = false", dialog)

    def test_escape_routes_both_popups_through_close_confirmation(self):
        self.assertIn("onActivated: patternFinderDialog.requestClose()", self.pattern)
        self.assertIn("onActivated: chartAnalysisDialog.requestClose()", self.qml)
        self.assertIn("onClosing: function(closeEvent)", self.pattern)
        self.assertIn("onClosing: function(closeEvent)", self.qml)


if __name__ == "__main__":
    unittest.main()
