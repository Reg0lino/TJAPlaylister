from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from tja_playlister_catalog import CatalogScanner, find_yataidon_database


def make_tja(path: Path, title: str, subtitle: str = "", genre: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = f"TITLE:{title}\nSUBTITLE:{subtitle}\n"
    if genre:
        text += f"GENRE:{genre}\n"
    text += "COURSE:Oni\nLEVEL:9\n#START\n1000,\n#END\n"
    path.write_text(text, encoding="utf-8")


def make_db(path: Path, rows: list[dict]) -> None:
    connection = sqlite3.connect(path)
    connection.execute(
        """CREATE TABLE song_cache (
            path TEXT, hash_0 TEXT, hash_1 TEXT, hash_2 TEXT, hash_3 TEXT, hash_4 TEXT,
            mtime INTEGER, size INTEGER, title TEXT, subtitle TEXT, levels TEXT
        )"""
    )
    for row in rows:
        connection.execute(
            "INSERT INTO song_cache VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                row["path"], row.get("hash_0", ""), row.get("hash_1", ""),
                row.get("hash_2", ""), row.get("hash_3", ""), row.get("hash_4", ""),
                row.get("mtime", 0), row.get("size"), row.get("title"),
                row.get("subtitle"), row.get("levels", "9,-1,-1,-1,-1"),
            ),
        )
    connection.commit()
    connection.close()


def cache_row(path: Path, hash_value: str, title: str, subtitle: str, songs_root: Path) -> dict:
    return {
        "path": "Songs\\" + str(path.relative_to(songs_root)).replace("/", "\\"),
        "hash_0": hash_value,
        "size": path.stat().st_size,
        "title": title,
        "subtitle": subtitle,
    }


class TestCatalogScanner(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.songs_root = self.base / "Songs"
        self.songs_root.mkdir()
        self.cache_db = self.base / "appdata" / "catalog_cache.sqlite3"
        self.ese_root = self.songs_root / "ESE-Version-Sorting"

    def tearDown(self):
        self.temp.cleanup()

    def test_full_songs_tree_is_catalog_and_ese_is_only_enrichment(self):
        ese_song = self.songs_root / "OfficialDB" / "Song A" / "Song A.tja"
        external_song = self.songs_root / "My Charts" / "Custom Song.tja"
        make_tja(ese_song, "Header A", "Header Artist", "Pop")
        make_tja(external_song, "Custom Song", "Me")
        hash_a = "a" * 32
        make_db(
            self.base / "scores.db",
            [
                cache_row(ese_song, hash_a, "Database A", "DB Artist", self.songs_root),
                cache_row(external_song, "b" * 32, "Custom Song", "Me", self.songs_root),
            ],
        )
        list_path = self.ese_root / "Arcade" / "37 Nijiiro" / "01 Pop" / "song_list.txt"
        list_path.parent.mkdir(parents=True)
        list_path.write_text(f"{hash_a}|Database A|DB Artist\n", encoding="utf-8")

        result = CatalogScanner(self.songs_root, self.cache_db).scan()
        songs = {row["title"]: row for row in result["songs"]}
        self.assertIn("Database A", songs)
        self.assertIn("Custom Song", songs)
        self.assertTrue(songs["Database A"]["in_ese"])
        self.assertEqual(songs["Database A"]["ese_platforms"], ["Arcade"])
        self.assertEqual(songs["Database A"]["ese_versions"], ["37 Nijiiro"])
        self.assertEqual(songs["Database A"]["ese_categories"], ["01 Pop"])
        self.assertFalse(songs["Custom Song"]["in_ese"])
        self.assertEqual(result["outside_ese_songs"], 1)
        self.assertEqual(result["tja_files"], 2)
        self.assertEqual(result["playlistable"], 2)

    def test_identical_hash_title_subtitle_copies_become_one_entry_with_multiple_paths(self):
        first = self.songs_root / "Folder A" / "Same.tja"
        second = self.songs_root / "Folder B" / "Copy.tja"
        make_tja(first, "First Header", "Artist")
        make_tja(second, "Second Header", "Other")
        same_hash = "c" * 32
        make_db(
            self.base / "scores.db",
            [
                cache_row(first, same_hash, "Same Song", "Artist", self.songs_root),
                cache_row(second, same_hash, "Same Song", "Artist", self.songs_root),
            ],
        )
        result = CatalogScanner(self.songs_root, self.cache_db).scan()
        self.assertEqual(result["tja_files"], 2)
        self.assertEqual(result["logical_songs"], 1)
        self.assertEqual(result["songs"][0]["duplicate_count"], 2)
        self.assertEqual(len(result["songs"][0]["paths"]), 2)

    def test_same_hash_with_different_metadata_remains_two_catalog_entries(self):
        first = self.songs_root / "Folder A" / "Same.tja"
        second = self.songs_root / "Folder B" / "Variant.tja"
        make_tja(first, "Same", "Artist A")
        make_tja(second, "Variant", "Artist B")
        same_hash = "d" * 32
        make_db(
            self.base / "scores.db",
            [
                cache_row(first, same_hash, "Same", "Artist A", self.songs_root),
                cache_row(second, same_hash, "Variant", "Artist B", self.songs_root),
            ],
        )
        result = CatalogScanner(self.songs_root, self.cache_db).scan()
        self.assertEqual(result["logical_songs"], 2)

    def test_catalog_preserves_tja_wave_reference_for_audio_playback(self):
        song = self.songs_root / "Custom Pack" / "Nonmatching Chart Filename.tja"
        song.parent.mkdir(parents=True, exist_ok=True)
        song.write_text(
            "TITLE:Display Song Title\nSUBTITLE:Artist\nWAVE:actual-audio-track.ogg\n#START\n1000,\n#END\n",
            encoding="utf-8",
        )
        result = CatalogScanner(self.songs_root, self.cache_db).scan()
        self.assertEqual(result["songs"][0]["wave"], "actual-audio-track.ogg")

    def test_old_metadata_cache_version_is_reparsed_to_capture_wave(self):
        song = self.songs_root / "Custom Pack" / "Song.tja"
        song.parent.mkdir(parents=True, exist_ok=True)
        song.write_text("TITLE:Song\nWAVE:song-audio.wav\n#START\n1000,\n#END\n", encoding="utf-8")
        scanner = CatalogScanner(self.songs_root, self.cache_db)
        scanner.scan()
        connection = sqlite3.connect(self.cache_db)
        cached_json = connection.execute(
            "SELECT metadata_json FROM catalog_files"
        ).fetchone()[0]
        cached_metadata = json.loads(cached_json)
        cached_metadata["_parser_version"] = 1
        connection.execute(
            "UPDATE catalog_files SET metadata_json = ?",
            (json.dumps(cached_metadata, ensure_ascii=False),),
        )
        connection.commit()
        connection.close()
        result = scanner.scan()
        self.assertEqual(result["parsed"], 1)
        self.assertEqual(result["songs"][0]["wave"], "song-audio.wav")

    def test_unhashed_tja_stays_visible_but_is_not_playlistable(self):
        song = self.songs_root / "New Chart" / "Fresh.tja"
        make_tja(song, "Fresh Chart", "Mapper")
        result = CatalogScanner(self.songs_root, self.cache_db).scan()
        self.assertEqual(result["logical_songs"], 1)
        self.assertEqual(result["playlistable"], 0)
        self.assertFalse(result["songs"][0]["playlistable"])
        self.assertEqual(result["songs"][0]["title"], "Fresh Chart")

    def test_stale_database_size_does_not_expose_old_chart_hash(self):
        song = self.songs_root / "New Chart" / "Fresh.tja"
        make_tja(song, "Fresh Chart", "Mapper")
        make_db(
            self.base / "scores.db",
            [cache_row(song, "e" * 32, "Old Cached Title", "Old Artist", self.songs_root)],
        )
        with song.open("a", encoding="utf-8") as stream:
            stream.write("// chart changed after YataiDON cache\n")
        result = CatalogScanner(self.songs_root, self.cache_db).scan()
        row = result["songs"][0]
        self.assertFalse(row["playlistable"])
        self.assertTrue(row["db_cache_stale"])
        self.assertEqual(row["title"], "Fresh Chart")
        self.assertEqual(result["stale_db_cache"], 1)

    def test_unchanged_files_reuse_local_metadata_cache(self):
        song = self.songs_root / "One" / "One.tja"
        make_tja(song, "One", "Artist")
        first = CatalogScanner(self.songs_root, self.cache_db).scan()
        second = CatalogScanner(self.songs_root, self.cache_db).scan()
        self.assertEqual(first["parsed"], 1)
        self.assertEqual(first["reused"], 0)
        self.assertEqual(second["parsed"], 0)
        self.assertEqual(second["reused"], 1)

    def test_changed_file_metadata_is_reparsed(self):
        song = self.songs_root / "One" / "One.tja"
        make_tja(song, "One", "Artist")
        scanner = CatalogScanner(self.songs_root, self.cache_db)
        scanner.scan()
        make_tja(song, "Updated One", "New Artist", "Rock")
        result = scanner.scan()
        self.assertEqual(result["parsed"], 1)
        self.assertEqual(result["songs"][0]["title"], "Updated One")
        self.assertEqual(result["songs"][0]["genre"], "Rock")

    def test_app_owned_and_ese_tja_folders_are_excluded_from_catalog(self):
        actual = self.songs_root / "Actual" / "Song.tja"
        make_tja(actual, "Actual Song")
        make_tja(self.ese_root / "Arcade" / "song.tja", "ESE Fake")
        make_tja(self.songs_root / "TJAPlaylister" / "Playlist A" / "song.tja", "Playlist Fake")
        result = CatalogScanner(self.songs_root, self.cache_db).scan()
        self.assertEqual(result["tja_files"], 1)
        self.assertEqual(result["songs"][0]["title"], "Actual Song")

    def test_local_taiko_categories_are_folder_based_and_fixed(self):
        expected = {
            "01 Pop": "Pop",
            "02 Anime": "Anime",
            "03 Vocaloid": "Vocaloid",
            "04 Children and Folk": "Children & Folk",
            "05 Variety": "Variety",
            "06 Classical": "Classical",
            "07 Game Music": "Game Music",
            "08 Kids": "Other",
            "09 Namco Original": "Namco Original",
            "Custom Folder": "Other",
        }
        for i, (folder, _category) in enumerate(expected.items()):
            chart = self.songs_root / "OfficialDB" / folder / f"Song {i}" / "chart.tja"
            make_tja(chart, f"Song {i}")

        result = CatalogScanner(self.songs_root, self.cache_db).scan()
        actual = {row["title"]: row["category"] for row in result["songs"]}
        for i, (folder, category) in enumerate(expected.items()):
            with self.subTest(folder=folder):
                self.assertEqual(actual[f"Song {i}"], category)
        self.assertEqual(result["categories"], ['Pop', 'Anime', 'Vocaloid', 'Children & Folk', 'Variety', 'Classical', 'Game Music', 'Namco Original', 'Other'])
        self.assertEqual(result["category_counts"]["Classical"], 1)
        self.assertEqual(result["category_counts"]["Other"], 2)

    def test_local_category_is_not_limited_by_ese_membership(self):
        chart = self.songs_root / "Custom Charts" / "06 Classical" / "My Custom Piece" / "chart.tja"
        make_tja(chart, "Local Classical")
        result = CatalogScanner(self.songs_root, self.cache_db).scan()
        row = result["songs"][0]
        self.assertEqual(row["category"], "Classical")
        self.assertFalse(row["in_ese"])

    def test_identical_logical_song_keeps_multiple_local_categories(self):
        first = self.songs_root / "OfficialDB" / "01 Pop" / "Song" / "chart.tja"
        second = self.songs_root / "Custom" / "02 Anime" / "Song" / "chart-copy.tja"
        make_tja(first, "Header A", "Artist")
        make_tja(second, "Header B", "Artist")
        same_hash = "f" * 32
        make_db(
            self.base / "scores.db",
            [
                cache_row(first, same_hash, "One Identity", "Artist", self.songs_root),
                cache_row(second, same_hash, "One Identity", "Artist", self.songs_root),
            ],
        )
        result = CatalogScanner(self.songs_root, self.cache_db).scan()
        self.assertEqual(result["logical_songs"], 1)
        self.assertEqual(result["songs"][0]["categories"], ["Pop", "Anime"])
        self.assertEqual(result["category_counts"]["Pop"], 1)
        self.assertEqual(result["category_counts"]["Anime"], 1)
        self.assertEqual(result["category_counts"]["Other"], 0)

    def test_catalog_retains_tja_title_filename_and_comment_aliases_for_batch_import(self):
        chart = self.songs_root / "Custom Pack" / "Filename Alias.tja"
        chart.parent.mkdir(parents=True, exist_ok=True)
        chart.write_text(
            "TITLE:Header Song\nCOMMENT:Mapper Credit\n// Inline Chart Note\n#START\n1000,\n#END\n",
            encoding="utf-8",
        )
        result = CatalogScanner(self.songs_root, self.cache_db).scan()
        row = result["songs"][0]
        self.assertEqual(row["tja_titles"], ["Header Song"])
        self.assertEqual(row["file_stems"], ["Filename Alias"])
        self.assertIn("Filename Alias.tja", row["file_names"])
        self.assertIn("Mapper Credit", row["comments"])
        self.assertIn("Inline Chart Note", row["comments"])

    def test_default_database_lookup_uses_yataidon_install_parent(self):
        self.songs_root.mkdir(exist_ok=True)
        db = self.base / "scores.db"
        db.touch()
        self.assertEqual(find_yataidon_database(self.songs_root), db)


if __name__ == "__main__":
    unittest.main()
