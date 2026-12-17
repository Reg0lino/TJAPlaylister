from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tja_playlister_pattern_finder import (
    analyze_library_patterns,
    resolve_pattern_scope_paths,
)


class PatternScopePathTests(unittest.TestCase):
    def setUp(self):
        self.catalog = [
            {
                "identity": "song-a",
                "selected": False,
                "paths": ["Songs/A/Chart.tja", "Songs/A Copy/Chart.tja"],
            },
            {
                "identity": "song-b",
                "selected": True,
                "path": "Songs/B/Chart.tja",
            },
            {
                "identity": "song-c",
                "selected": True,
                "paths": ["Songs/C/Chart.tja", "Songs/C/readme.txt"],
            },
        ]
        self.playlist = [
            {"identity": "song-a", "selected": True, "available": True},
            {"identity": "song-b", "selected": False, "available": True},
            {"identity": "missing-song", "selected": False, "available": False},
        ]

    def test_selected_playlist_scope_includes_only_checked_available_tracks(self):
        result = resolve_pattern_scope_paths(self.catalog, self.playlist, "playlist_selected")
        self.assertEqual(result["scope_label"], "Selected playlist tracks")
        self.assertEqual(result["logical_song_count"], 1)
        self.assertEqual(result["unavailable_song_count"], 0)
        self.assertEqual(result["paths"], [
            "Songs/A Copy/Chart.tja",
            "Songs/A/Chart.tja",
        ])

    def test_current_playlist_scope_includes_all_available_playlist_tracks(self):
        result = resolve_pattern_scope_paths(self.catalog, self.playlist, "playlist_all")
        self.assertEqual(result["logical_song_count"], 2)
        self.assertEqual(result["unavailable_song_count"], 1)
        self.assertEqual(len(result["paths"]), 3)
        self.assertIn("Songs/B/Chart.tja", result["paths"])

    def test_selected_catalog_scope_uses_catalog_checkboxes(self):
        result = resolve_pattern_scope_paths(self.catalog, self.playlist, "catalog_selected")
        self.assertEqual(result["logical_song_count"], 2)
        self.assertEqual(result["unavailable_song_count"], 0)
        self.assertEqual(result["paths"], [
            "Songs/B/Chart.tja",
            "Songs/C/Chart.tja",
        ])

    def test_entire_library_scope_includes_all_physical_copies(self):
        result = resolve_pattern_scope_paths(self.catalog, self.playlist, "library")
        self.assertEqual(result["logical_song_count"], 3)
        self.assertEqual(len(result["paths"]), 4)
        self.assertEqual(result["scope_label"], "Entire library")

    def test_physical_paths_are_deduplicated_across_logical_rows(self):
        catalog = [
            {"identity": "first", "paths": ["Songs/shared.tja"]},
            {"identity": "second", "paths": ["Songs/shared.tja", "Songs/other.tja"]},
        ]
        result = resolve_pattern_scope_paths(catalog, [], "library")
        self.assertEqual(result["paths"], ["Songs/other.tja", "Songs/shared.tja"])

    def test_non_tja_files_are_ignored(self):
        catalog = [{"identity": "song", "paths": ["Songs/Chart.tja", "Songs/cover.png"]}]
        result = resolve_pattern_scope_paths(catalog, [], "library")
        self.assertEqual(result["paths"], ["Songs/Chart.tja"])

    def test_unknown_scope_is_rejected(self):
        with self.assertRaises(ValueError):
            resolve_pattern_scope_paths(self.catalog, self.playlist, "everything-ish")

    def test_selected_playlist_scope_can_be_empty_without_falling_back_to_library(self):
        playlist = [{"identity": "song-a", "selected": False}]
        result = resolve_pattern_scope_paths(self.catalog, playlist, "playlist_selected")
        self.assertEqual(result["paths"], [])
        self.assertEqual(result["logical_song_count"], 0)


class ScopedDensityPersistenceTests(unittest.TestCase):
    def test_focused_scan_does_not_overwrite_library_density_calibration(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            songs = base / "Songs"
            songs.mkdir()
            analysis = base / "tja_analysis"
            calibration_path = analysis / "density_calibration.json"
            calibration_path.parent.mkdir(parents=True)
            calibration_path.write_text('{"sentinel": "keep"}', encoding="utf-8")

            def fake_iterator(paths, songs_root, analysis_dir, progress_callback=None):
                return []

            result = analyze_library_patterns(
                ["Songs/one.tja"], songs, analysis, fake_iterator,
                persist_calibration=False,
                scope_label="Selected playlist tracks",
                logical_song_count=1,
            )
            self.assertEqual(calibration_path.read_text(encoding="utf-8"), '{"sentinel": "keep"}')
            self.assertFalse(result["density_calibration_persisted"])
            self.assertEqual(result["density_calibration_file"], "")
            self.assertEqual(result["summary"]["scope_label"], "Selected playlist tracks")
            self.assertEqual(result["summary"]["logical_song_count"], 1)

    def test_explicit_library_scan_still_persists_density_calibration(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            songs = base / "Songs"
            songs.mkdir()
            analysis = base / "tja_analysis"

            def fake_iterator(paths, songs_root, analysis_dir, progress_callback=None):
                return []

            result = analyze_library_patterns(["Songs/one.tja"], songs, analysis, fake_iterator)
            self.assertTrue(result["density_calibration_persisted"])
            self.assertTrue((analysis / "density_calibration.json").is_file())


if __name__ == "__main__":
    unittest.main()
