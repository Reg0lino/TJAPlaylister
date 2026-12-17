from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tja_playlister_pattern_actions import append_pattern_match_songs, resolve_pattern_playlist_rows


class PatternFinderPlaylistResolutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "Songs"
        self.root.mkdir()
        self.one = self.root / "Pack A" / "Song.tja"
        self.copy = self.root / "Pack B" / "Song Copy.tja"
        self.other = self.root / "Pack C" / "Other.tja"
        for path in (self.one, self.copy, self.other):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("#START\n1,\n#END\n", encoding="utf-8")

        self.song = {
            "identity": "logical-song-1",
            "hash": "ABC123",
            "title": "Song",
            "subtitle": "Artist",
            "playlistable": True,
            "path": str(self.one),
            "paths": [str(self.one), str(self.copy)],
        }
        self.other_song = {
            "identity": "logical-song-2",
            "hash": "DEF456",
            "title": "Other",
            "subtitle": "Artist 2",
            "playlistable": True,
            "path": str(self.other),
            "paths": [str(self.other)],
        }

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_repeated_branch_rows_and_physical_copies_collapse_to_one_logical_song(self):
        result = resolve_pattern_playlist_rows(
            ["Pack A/Song.tja", "Pack A/Song.tja", "Pack B/Song Copy.tja"],
            [self.song],
            self.root,
        )
        self.assertEqual(len(result["songs"]), 1)
        self.assertEqual(result["songs"][0]["hash"], "ABC123")
        self.assertEqual(result["duplicate_paths"], 1)
        self.assertEqual(result["duplicate_songs"], 1)

    def test_distinct_logical_songs_remain_distinct(self):
        result = resolve_pattern_playlist_rows(
            ["Pack A/Song.tja", "Pack C/Other.tja"],
            [self.song, self.other_song],
            self.root,
        )
        self.assertEqual([row["hash"] for row in result["songs"]], ["ABC123", "DEF456"])

    def test_traversal_and_absolute_paths_are_rejected(self):
        outside = self.root.parent / "outside.tja"
        outside.write_text("#START\n1,\n#END\n", encoding="utf-8")
        result = resolve_pattern_playlist_rows(
            ["../outside.tja", str(self.one), "Pack A/Song.tja"],
            [self.song],
            self.root,
        )
        self.assertEqual(len(result["songs"]), 1)
        self.assertEqual(result["rejected_paths"], 2)

    def test_non_tja_and_missing_paths_are_not_returned(self):
        text_file = self.root / "readme.txt"
        text_file.write_text("not a chart", encoding="utf-8")
        result = resolve_pattern_playlist_rows(
            ["Pack A/missing.tja", "readme.txt"],
            [self.song],
            self.root,
        )
        self.assertEqual(result["songs"], [])
        self.assertEqual(result["missing_paths"], 1)
        self.assertEqual(result["rejected_paths"], 1)

    def test_existing_catalog_row_path_is_used_when_paths_list_is_absent(self):
        row = dict(self.other_song)
        row.pop("paths")
        result = resolve_pattern_playlist_rows(["Pack C/Other.tja"], [row], self.root)
        self.assertEqual(len(result["songs"]), 1)

    def test_path_inside_songs_but_not_in_catalog_is_reported_missing(self):
        result = resolve_pattern_playlist_rows(["Pack C/Other.tja"], [self.song], self.root)
        self.assertEqual(result["songs"], [])
        self.assertEqual(result["missing_paths"], 1)


class PatternFinderPlaylistAppendTests(unittest.TestCase):
    def test_new_songs_append_without_reordering_existing_entries(self):
        entries = [
            {"hash": "OLD1", "title": "First", "subtitle": "A"},
            {"hash": "OLD2", "title": "Second", "subtitle": "B"},
        ]
        original = [dict(row) for row in entries]
        songs = [
            {"hash": "NEW1", "title": "Third", "subtitle": "C", "playlistable": True},
            {"hash": "NEW2", "title": "Fourth", "subtitle": "D", "playlistable": True},
        ]
        result = append_pattern_match_songs(entries, songs)
        self.assertEqual(entries[:2], original)
        self.assertEqual([row["hash"] for row in entries], ["OLD1", "OLD2", "NEW1", "NEW2"])
        self.assertEqual(result, {"added": 2, "already_present": 0, "not_playlistable": 0})

    def test_existing_and_repeated_matches_are_not_added_twice(self):
        entries = [{"hash": "ABC", "title": "Song", "subtitle": "Artist"}]
        songs = [
            {"hash": "ABC", "title": "Song", "subtitle": "Artist", "playlistable": True},
            {"hash": "NEW", "title": "New", "subtitle": "Artist", "playlistable": True},
            {"hash": "NEW", "title": "New", "subtitle": "Artist", "playlistable": True},
        ]
        result = append_pattern_match_songs(entries, songs)
        self.assertEqual(len(entries), 2)
        self.assertEqual(result, {"added": 1, "already_present": 2, "not_playlistable": 0})

    def test_charts_without_valid_yataidon_hash_are_skipped(self):
        entries = []
        result = append_pattern_match_songs(entries, [
            {"hash": "", "title": "No Hash", "subtitle": "", "playlistable": False},
            {"hash": "OK", "title": "Valid", "subtitle": "", "playlistable": True},
        ])
        self.assertEqual([row["hash"] for row in entries], ["OK"])
        self.assertEqual(result, {"added": 1, "already_present": 0, "not_playlistable": 1})


if __name__ == "__main__":
    unittest.main()
