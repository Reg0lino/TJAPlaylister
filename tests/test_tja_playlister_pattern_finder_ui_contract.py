from __future__ import annotations

import unittest
from pathlib import Path


class PatternFinderUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qml = (root / "qml" / "Main.qml").read_text(encoding="utf-8") + "\n" + (root / "qml" / "PatternFinderWindow.qml").read_text(encoding="utf-8")
        cls.app = (root / "tja_playlister_app.py").read_text(encoding="utf-8")

    def test_library_analysis_is_available_from_the_main_header(self):
        self.assertIn('text: "◎ DNA EXPLORER"', self.qml)
        self.assertIn("backend.runPatternFinder(patternFinderDialog.scopeCode())", self.qml)
        self.assertIn("def runPatternFinder(self, scope: str)", self.app)

    def test_pattern_finder_supports_triples_quads_and_signature_filtering(self):
        self.assertIn('model: ["TRIPLES", "QUADS", "ALL"]', self.qml)
        self.assertIn("function visiblePatterns()", self.qml)
        self.assertIn("patternFinderDialog.selectedPattern()", self.qml)

    def test_chart_matches_keep_physical_path_course_and_branch_scope(self):
        for field in ("source_path", "course", "scope", "sample_occurrences"):
            self.assertIn(field, self.qml)
        self.assertIn("openPatternChartFolder(modelData.source_path)", self.qml)

    def test_all_filter_distinguishes_triples_and_quads_with_the_same_signature(self):
        self.assertIn("function patternKey(item)", self.qml)
        self.assertIn("selectedPatternKey", self.qml)
        self.assertIn('modelData.kind === "Triples" ? "TRI" : "QUAD"', self.qml)

    def test_large_match_lists_use_virtualized_list_view(self):
        self.assertIn("id: patternMatchesList", self.qml)
        self.assertIn("model: patternFinderDialog.visibleMatches()", self.qml)
        self.assertIn("function visibleMatches()", self.qml)

    def test_pattern_complexity_sort_uses_explicit_simplest_first_tiers(self):
        self.assertIn("function patternSimplicityRank(item)", self.qml)
        for signature in (
            'signature === "DDD" || signature === "KKK"',
            'signature === "DDDD" || signature === "KKKK"',
            'signature === "DDKK" || signature === "KKDD"',
            'signature === "DDK" || signature === "KKD"',
        ):
            self.assertIn(signature, self.qml)
        self.assertIn("patternSimplicityRank(a) - patternSimplicityRank(b)", self.qml)
        self.assertIn("patternSimplicityRank(b) - patternSimplicityRank(a)", self.qml)

    def test_density_calibration_and_progress_are_visible(self):
        self.assertIn("density_calibration", self.qml)
        self.assertIn("patternFinderProgressTotal", self.qml)
        self.assertIn("patternFinderStatus", self.qml)

    def test_bridge_uses_a_background_worker_and_keeps_analysis_thread_managed(self):
        self.assertIn("class PatternFinderWorker(QObject):", self.app)
        self.assertIn("_pattern_finder_thread", self.app)
        self.assertIn("pattern_thread.wait()", self.app)
        self.assertIn("Wait for whole-library DNA Explorer analysis to finish before refreshing Songs.", self.app)
        self.assertIn("Wait for whole-library DNA Explorer analysis to finish before changing the Songs folder.", self.app)
        self.assertIn('enabled: !backend.patternFinderBusy', self.qml)

    def test_dna_explorer_defaults_to_all_and_results_open_dna_profiles(self):
        self.assertIn("property int kindIndex: 2", self.qml)
        self.assertIn('model: ["TRIPLES", "QUADS", "ALL"]', self.qml)
        self.assertIn('text: "DNA"', self.qml)
        self.assertIn("backend.analyzeChartPath(modelData.source_path)", self.qml)
        self.assertIn("def analyzeChartPath(self, source_path: str)", self.app)
        self.assertIn("def _start_chart_analysis_paths(self, paths: list[str])", self.app)


if __name__ == "__main__":
    unittest.main()
