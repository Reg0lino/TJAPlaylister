from __future__ import annotations

import unittest
from pathlib import Path


class PatternFinderScopeUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qml = (root / "qml" / "Main.qml").read_text(encoding="utf-8")
        cls.app = (root / "tja_playlister_app.py").read_text(encoding="utf-8")
        cls.finder = (root / "tja_playlister_pattern_finder.py").read_text(encoding="utf-8")

    def test_pattern_finder_dialog_is_size_constrained_and_scrollable(self):
        self.assertIn("width: Math.min(1240, window.width - 96)", self.qml)
        self.assertIn("height: Math.min(900, window.height - 48)", self.qml)
        self.assertIn("contentItem: ScrollView", self.qml)
        self.assertIn("id: patternFinderScroll", self.qml)

    def test_explicit_scan_scopes_are_offered_and_full_library_is_not_default(self):
        for value in ("playlist_selected", "playlist_all", "catalog_selected", "library"):
            self.assertIn(value, self.finder)
        self.assertIn("scopeIndex = 0", self.qml)
        self.assertIn("RUN FOCUSED ANALYSIS", self.qml)
        self.assertIn("ANALYZE FULL LIBRARY", self.qml)

    def test_playlist_tracks_can_be_selected_without_changing_playlist_order(self):
        self.assertIn("SelectedRole = TitleRole + 7", self.app)
        self.assertIn("def setPlaylistSongSelected", self.app)
        self.assertIn("def selectAllPlaylistSongs", self.app)
        self.assertIn("def clearPlaylistSongSelection", self.app)
        self.assertIn("_playlist_rows = []  # Selection belongs to the playlist currently being edited.", self.app)
        self.assertIn("onTapped: bridge.setPlaylistSongSelected(index, !model.selected)", self.qml)

    def test_focused_scope_uses_the_selected_playlist_and_catalog_rows(self):
        self.assertIn("resolve_pattern_scope_paths(", self.app)
        self.assertIn("self._playlist_rows", self.app)
        self.assertIn("self._catalog_rows", self.app)
        self.assertIn("bridge.playlistSelectedCount", self.qml)

    def test_focused_density_profile_cannot_replace_library_calibration(self):
        self.assertIn("persist_calibration=persist_calibration", self.app)
        self.assertIn("persist_calibration: bool = True", self.finder)
        self.assertIn("saved library cut-offs unchanged", self.app)


if __name__ == "__main__":
    unittest.main()
