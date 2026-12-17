from __future__ import annotations

import unittest
from pathlib import Path


class ChartDnaUiRedesignContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qml = (Path(__file__).resolve().parents[1] / "qml" / "Main.qml").read_text(encoding="utf-8")

    def test_catalog_cards_have_explicit_dna_action(self):
        self.assertIn('text: "DNA"', self.qml)
        self.assertIn("onClicked: bridge.analyzeChart(model.identity)", self.qml)

    def test_single_song_report_is_text_first_and_has_one_internal_scroll_region(self):
        start = self.qml.index("// CHART_DNA_SINGLE_SONG_UI_REDESIGN_VERSION = 1")
        end = self.qml.index("id: chartAnalysisCloseConfirm", start)
        dialog = self.qml[start:end]
        self.assertIn('text: "CHART DNA"', dialog)
        self.assertIn("id: chartAnalysisDetailsScroll", dialog)
        self.assertEqual(dialog.count("ScrollView {"), 1)
        self.assertNotIn("GridLayout {", dialog)
        self.assertIn("font.pixelSize: Math.round(14 * window.baseFontScale)", dialog)
        self.assertIn("PATTERN OCCURRENCES", dialog)
        self.assertIn("MECHANICS & TIMING", dialog)

    def test_single_song_report_keeps_course_branch_and_occurrence_details(self):
        for field in ("buildScopeChoices()", "chartAnalysisBranchScopeCombo", "branch_sections", "intervals_beats", "intervals_seconds", "contextText(modelData)"):
            self.assertIn(field, self.qml)

    def test_running_single_song_analysis_has_close_confirmation(self):
        start = self.qml.index("// CHART_DNA_SINGLE_SONG_UI_REDESIGN_VERSION = 1")
        end = self.qml.index("id: chartAnalysisCloseConfirm", start)
        dialog = self.qml[start:end]
        self.assertIn("closePolicy: Popup.NoAutoClose", dialog)
        self.assertIn("function requestClose()", dialog)
        self.assertIn("chartAnalysisCloseConfirm.open()", dialog)
        self.assertIn("Overlay.modal: Rectangle", dialog)

    def test_escape_routes_both_popups_through_close_confirmation(self):
        start = self.qml.index('Shortcut {\n        sequence: "Escape"')
        end = self.qml.index("    }", start) + 5
        shortcut = self.qml[start:end]
        self.assertIn("patternFinderDialog.requestClose()", shortcut)
        self.assertIn("chartAnalysisDialog.requestClose()", shortcut)
        self.assertIn("!patternFinderCloseConfirm.visible", shortcut)
        self.assertIn("!chartAnalysisCloseConfirm.visible", shortcut)


if __name__ == "__main__":
    unittest.main()
