from __future__ import annotations

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class DnaProfileEntryUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        cls.explorer = (ROOT / "qml" / "PatternFinderWindow.qml").read_text(encoding="utf-8")
        cls.app = (ROOT / "tja_playlister_app.py").read_text(encoding="utf-8")
        ast.parse(cls.app)

    def test_playlist_entries_have_a_dna_profile_action(self):
        start = self.main.index("id: playlistList")
        folder = self.main.index("bridge.openPlaylistSongFolder(index)", start)
        play = self.main.index("bridge.playPlaylistSong(index)", folder)
        row_actions = self.main[start:play]
        self.assertIn('text: "DNA"', row_actions)
        self.assertIn("onClicked: bridge.analyzeChart(model.identity)", row_actions)
        self.assertIn("model.available && model.identity.length > 0", row_actions)

    def test_explorer_chart_results_have_a_dna_profile_action(self):
        start = self.explorer.index("id: patternMatchesList")
        folder = self.explorer.index("backend.openPatternChartFolder(modelData.source_path)", start)
        row_actions = self.explorer[start:folder]
        self.assertIn('text: "DNA"', row_actions)
        self.assertIn("backend.analyzeChartPath(modelData.source_path)", row_actions)

    def test_explorer_pattern_filter_defaults_to_all(self):
        self.assertIn('model: ["TRIPLES", "QUADS", "ALL"]', self.explorer)
        self.assertIn("property int kindIndex: 2", self.explorer)

    def test_path_action_is_contained_and_resolves_to_a_catalog_identity(self):
        self.assertIn("def analyzeChartPath(self, source_path: str)", self.app)
        self.assertIn("chart.relative_to(root)", self.app)
        self.assertIn("self.analyzeChart(identity)", self.app)
        self.assertEqual(self.app.count("def _on_chart_analysis_progress("), 1)


if __name__ == "__main__":
    unittest.main()
