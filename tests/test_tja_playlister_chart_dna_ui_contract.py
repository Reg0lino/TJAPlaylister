from __future__ import annotations

import unittest
from pathlib import Path


class ChartDnaUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.qml_path = Path(__file__).resolve().parents[1] / "qml" / "ChartDnaWindow.qml"
        cls.qml = cls.qml_path.read_text(encoding="utf-8")

    def test_branch_scope_selector_is_present(self):
        self.assertIn("id: chartAnalysisBranchScopeCombo", self.qml)
        self.assertIn("function buildScopeChoices()", self.qml)
        self.assertIn("branch_sections", self.qml)
        self.assertIn("continuation_clock_branch", self.qml)

    def test_branch_metrics_and_tags_are_selected_independently(self):
        self.assertIn("property var selectedScope", self.qml)
        self.assertIn("selectedScope.metrics", self.qml)
        self.assertIn("selectedScope.tags", self.qml)

    def test_pattern_explorer_supports_triples_and_quads(self):
        self.assertIn("id: chartAnalysisPatternKindCombo", self.qml)
        self.assertIn("function patternRows()", self.qml)
        self.assertIn("triple_patterns", self.qml)
        self.assertIn("quad_patterns", self.qml)

    def test_pattern_occurrences_show_exact_chart_positions_and_spacing(self):
        self.assertIn("function occurrenceRows()", self.qml)
        self.assertIn("start_measure", self.qml)
        self.assertIn("start_slot", self.qml)
        self.assertIn("intervals_beats", self.qml)
        self.assertIn("intervals_seconds", self.qml)
        self.assertIn("PATTERN OCCURRENCES", self.qml)

    def test_automatic_tags_include_human_readable_explanations(self):
        self.assertIn("chartAnalysisTagList", self.qml)
        self.assertIn("modelData.group", self.qml)
        self.assertIn("modelData.reason", self.qml)
        self.assertIn("Low / Medium / High density bands will be calibrated", self.qml)

    def test_meter_mix_threshold_and_3_4_odd_metrics_are_present(self):
        self.assertIn('TIME SIGNATURE MIX', self.qml)
        self.assertIn('meterThresholdPercent', self.qml)
        self.assertIn('three_four_percentage', self.qml)
        self.assertIn('odd_meter_percentage', self.qml)
        self.assertIn('Minimum usage threshold', self.qml)

    def test_scope_and_pattern_selection_reset_on_course_changes(self):
        self.assertGreaterEqual(self.qml.count("scopeIndex = 0"), 2)
        self.assertIn("selectedPatternSignature = \"\"", self.qml)


    def test_dense_passages_show_measure_ranges_and_peak_context(self):
        self.assertIn("DENSE PASSAGES", self.qml)
        self.assertIn("dense_passages", self.qml)
        self.assertIn("peak_measure", self.qml)
        self.assertIn("gogo_measure_count", self.qml)


if __name__ == "__main__":
    unittest.main()
