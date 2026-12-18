from __future__ import annotations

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
