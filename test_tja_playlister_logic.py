from __future__ import annotations

import unittest
from pathlib import Path

from tja_playlister_logic import (
    CATEGORY_OPTIONS,
    OTHER_CATEGORY,
    catalog_sort_key,
    category_from_folder_name,
    classify_tja_category,
    move_list_item,
    normalize_search_query,
)


class TestCategoryClassification(unittest.TestCase):
    def test_fixed_options_contain_eight_taiko_categories_and_other(self):
        self.assertEqual(
            CATEGORY_OPTIONS,
            (
                "All Categories",
                "Pop",
                "Anime",
                "Vocaloid",
                "Children & Folk",
                "Variety",
                "Classical",
                "Game Music",
                "Namco Original",
                "Other",
            ),
        )

    def test_category_labels_are_unumbered_and_kids_is_absent(self):
        self.assertNotIn("Kids", CATEGORY_OPTIONS)
        self.assertFalse(any(label[:1].isdigit() for label in CATEGORY_OPTIONS))

    def test_numeric_prefixes_are_normalized(self):
        samples = {
            "01 Pop": "Pop",
            "Anime": "Anime",
            "03_Vocaloid": "Vocaloid",
            "04 Children and Folk": "Children & Folk",
            "05 Variety": "Variety",
            "06 Classical": "Classical",
            "07 Game Music": "Game Music",
            "09 Namco Original": "Namco Original",
        }
        for folder, expected in samples.items():
            with self.subTest(folder=folder):
                self.assertEqual(category_from_folder_name(folder), expected)

    def test_japanese_category_names_are_recognized(self):
        samples = {
            "ポップス": "Pop",
            "アニメ": "Anime",
            "ボーカロイド曲": "Vocaloid",
            "童謡": "Children & Folk",
            "バラエティ": "Variety",
            "クラシック": "Classical",
            "ゲームミュージック": "Game Music",
            "ナムコオリジナル": "Namco Original",
        }
        for folder, expected in samples.items():
            with self.subTest(folder=folder):
                self.assertEqual(category_from_folder_name(folder), expected)

    def test_kids_is_not_a_taiko_category(self):
        self.assertIsNone(category_from_folder_name("08 Kids"))
        self.assertIsNone(category_from_folder_name("キッズ"))
        root = Path("/fake/Songs")
        chart = root / "OfficialDB" / "08 Kids" / "Song" / "chart.tja"
        self.assertEqual(classify_tja_category(chart, root), OTHER_CATEGORY)

    def test_unknown_parent_folder_is_other(self):
        root = Path("/fake/Songs")
        chart = root / "My Custom Pack" / "Song" / "chart.tja"
        self.assertEqual(classify_tja_category(chart, root), OTHER_CATEGORY)

    def test_category_is_read_from_parent_of_song_folder(self):
        root = Path("/fake/Songs")
        chart = root / "OfficialDB" / "06 Classical" / "Minuet" / "Minuet.tja"
        self.assertEqual(classify_tja_category(chart, root), "Classical")

    def test_chart_stored_directly_in_category_folder_is_supported(self):
        root = Path("/fake/Songs")
        chart = root / "OfficialDB" / "02 Anime" / "chart.tja"
        self.assertEqual(classify_tja_category(chart, root), "Anime")

    def test_nearest_recognized_category_folder_wins(self):
        root = Path("/fake/Songs")
        chart = root / "OfficialDB" / "06 Classical" / "Subpack" / "Minuet" / "Minuet.tja"
        self.assertEqual(classify_tja_category(chart, root), "Classical")

    def test_path_outside_songs_root_is_other(self):
        self.assertEqual(
            classify_tja_category(Path("/other/01 Pop/Song/chart.tja"), Path("/fake/Songs")),
            OTHER_CATEGORY,
        )


class TestSmallUiLogic(unittest.TestCase):
    def test_search_does_not_filter_until_three_characters(self):
        self.assertEqual(normalize_search_query("a"), "")
        self.assertEqual(normalize_search_query("ab"), "")
        self.assertEqual(normalize_search_query("abc"), "abc")
        self.assertEqual(normalize_search_query("  System   of  "), "system of")

    def test_move_item_moves_to_final_zero_based_position(self):
        items = ["A", "B", "C", "D"]
        self.assertTrue(move_list_item(items, 1, 3))
        self.assertEqual(items, ["A", "C", "D", "B"])
        self.assertTrue(move_list_item(items, 3, 0))
        self.assertEqual(items, ["B", "A", "C", "D"])

    def test_move_item_rejects_invalid_or_noop_moves(self):
        items = ["A", "B"]
        self.assertFalse(move_list_item(items, -1, 1))
        self.assertFalse(move_list_item(items, 0, 2))
        self.assertFalse(move_list_item(items, 1, 1))
        self.assertEqual(items, ["A", "B"])

    def test_sort_keys_cover_requested_fields(self):
        row = {
            "title": "Song",
            "subtitle": "Artist",
            "last_modified": 10,
            "genre": "Game",
            "category": "Game Music",
            "categories": ["Game Music"],
            "ese_versions": ["Arcade 2025"],
            "ese_categories": ["07 Game Music"],
            "path": "/Songs/Game Song/Song.tja",
            "levels": "5,9,10,-1,-1",
        }
        keys = (
            "title", "artist", "modified", "genre", "category",
            "ese version", "ese category", "song folder", "difficulty",
        )
        for key in keys:
            with self.subTest(key=key):
                value = catalog_sort_key(row, key)
                self.assertIsInstance(value, tuple)
                self.assertEqual(len(value), 3)

    def test_sort_keys_order_by_expected_primary_field(self):
        pop = {"title": "Z", "subtitle": "A", "genre": "Pop", "category": "Pop", "categories": ["Pop"], "last_modified": 1, "path": "/a/Song/one.tja", "levels": "5,-1"}
        anime = {"title": "A", "subtitle": "Z", "genre": "Anime", "category": "Anime", "categories": ["Anime"], "last_modified": 2, "path": "/b/Song/two.tja", "levels": "10,-1"}
        self.assertLess(catalog_sort_key(anime, "title"), catalog_sort_key(pop, "title"))
        self.assertLess(catalog_sort_key(pop, "artist"), catalog_sort_key(anime, "artist"))
        self.assertLess(catalog_sort_key(anime, "modified"), catalog_sort_key(pop, "modified"))
        self.assertLess(catalog_sort_key(pop, "category"), catalog_sort_key(anime, "category"))
        self.assertLess(catalog_sort_key(anime, "difficulty"), catalog_sort_key(pop, "difficulty"))

    def test_other_and_unclassified_are_last_for_every_arrange_mode(self):
        classified = {
            "title": "Zulu 10",
            "subtitle": "Artist Z",
            "genre": "Rock",
            "category": "Pop",
            "categories": ["Pop"],
            "last_modified": 1,
            "ese_versions": ["Arcade 2024"],
            "ese_categories": ["Pop"],
            "path": "/Songs/Pack 2/Song/chart.tja",
            "levels": "10,9,-1",
        }
        unclassified = {
            **classified,
            "title": "Aardvark 1",
            "category": "Other",
            "categories": ["Other"],
            "last_modified": 999,
            "path": "/Songs/Pack 1/Song/chart.tja",
        }
        keys = (
            "title", "artist", "modified", "genre", "category",
            "ese version", "ese category", "song folder", "difficulty",
        )
        for key in keys:
            with self.subTest(sort_key=key):
                self.assertGreater(catalog_sort_key(unclassified, key), catalog_sort_key(classified, key))

    def test_natural_sort_handles_embedded_numbers(self):
        song_2 = {"title": "Song 2", "category": "Pop", "categories": ["Pop"]}
        song_10 = {"title": "Song 10", "category": "Pop", "categories": ["Pop"]}
        self.assertLess(catalog_sort_key(song_2, "title"), catalog_sort_key(song_10, "title"))

    def test_missing_values_sort_after_populated_values_for_the_selected_field(self):
        populated = {
            "title": "Song A", "subtitle": "A Artist", "genre": "Rock",
            "category": "Pop", "categories": ["Pop"], "last_modified": 10,
            "ese_versions": ["Arcade 2"], "ese_categories": ["Pop"],
            "song_folder": "Pack 2/Song", "path": "/Songs/Pack 2/Song/chart.tja",
            "levels": "5,7,9,-1,-1",
        }
        empty_fields = {
            **populated, "subtitle": "", "genre": "", "last_modified": None,
            "ese_versions": [], "ese_categories": [], "song_folder": "",
            "path": "", "levels": "-1,-1,-1,-1,-1",
        }
        for key in ("artist", "modified", "genre", "ese version", "ese category", "song folder", "difficulty"):
            with self.subTest(sort_key=key):
                self.assertLess(catalog_sort_key(populated, key), catalog_sort_key(empty_fields, key))

    def test_other_category_stays_below_missing_values_in_other_arrangements(self):
        classified_without_field = {
            "title": "Aardvark", "subtitle": "", "genre": "", "category": "Pop",
            "categories": ["Pop"], "ese_versions": [], "path": "/Songs/Pack/Song/chart.tja",
            "song_folder": "Pack/Song", "levels": "-1,-1,-1,-1,-1",
        }
        unclassified_with_field = {
            "title": "Zulu", "subtitle": "Known Artist", "genre": "Rock", "category": "Other",
            "categories": ["Other"], "ese_versions": ["Arcade 1"], "path": "/Songs/Unknown/Song/chart.tja",
            "song_folder": "Unknown/Song", "levels": "10,-1,-1,-1,-1",
        }
        for key in ("artist", "genre", "ese version", "difficulty", "song folder"):
            with self.subTest(sort_key=key):
                self.assertLess(
                    catalog_sort_key(classified_without_field, key),
                    catalog_sort_key(unclassified_with_field, key),
                )



if __name__ == "__main__":
    unittest.main()
