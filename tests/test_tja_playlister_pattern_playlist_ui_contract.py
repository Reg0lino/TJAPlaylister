from __future__ import annotations

import unittest
from pathlib import Path


class PatternFinderPlaylistUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qml = (root / "qml" / "Main.qml").read_text(encoding="utf-8") + "\n" + (root / "qml" / "PatternFinderWindow.qml").read_text(encoding="utf-8")
        cls.app = (root / "tja_playlister_app.py").read_text(encoding="utf-8")

    def test_pattern_finder_has_per_match_selection_and_bulk_controls(self):
        for marker in (
            "property var selectedMatchPaths: []",
            "function isMatchSelected(sourcePath)",
            "function toggleMatch(sourcePath)",
            "function selectAllVisibleMatches()",
            'text: "SELECT ALL"',
            'text: "CLEAR"',
        ):
            self.assertIn(marker, self.qml)

    def test_changing_pattern_or_rescanning_clears_stale_match_selection(self):
        self.assertIn("function setSelectedPattern(key)", self.qml)
        self.assertIn("if (next !== selectedPatternKey)\n                selectedMatchPaths = []", self.qml)
        self.assertIn("patternFinderDialog.setSelectedPattern(patternFinderDialog.patternKey(modelData))", self.qml)
        self.assertIn("patternFinderDialog.clearMatchSelection()\n                        backend.runPatternFinder", self.qml)
        self.assertIn("patternFinderDialog.scopeIndex = index\n                        patternFinderDialog.clearMatchSelection()", self.qml)

    def test_selected_matches_can_be_added_to_the_current_playlist(self):
        self.assertIn('text: "ADD " + patternFinderDialog.selectedMatchPaths.length + " TO PLAYLIST"', self.qml)
        self.assertIn("backend.addPatternFinderMatches(JSON.stringify(patternFinderDialog.selectedMatchPaths))", self.qml)
        self.assertIn("def addPatternFinderMatches(self, source_paths_json: str)", self.app)

    def test_match_selection_is_visibly_outlined_and_action_is_disabled_during_scans(self):
        self.assertIn('patternFinderDialog.isMatchSelected(modelData.source_path) ? hostWindow.taikoYellow : hostWindow.line', self.qml)
        self.assertIn("!backend.patternFinderBusy && !backend.chartAnalysisBusy && !backend.isBusy", self.qml)

    def test_playlist_action_resolves_catalog_rows_and_reuses_safe_append_helper(self):
        self.assertIn("resolve_pattern_playlist_rows(", self.app)
        self.assertIn("append_pattern_match_songs(self._current_entries, songs)", self.app)
        self.assertIn("self._sync_playlist_model()", self.app)


if __name__ == "__main__":
    unittest.main()
