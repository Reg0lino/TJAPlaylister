import unittest

from tja_playlister_integrity import validate_playlist_name
from tja_playlister_logic import CATEGORY_OPTIONS, catalog_sort_key, move_list_item


class TestTJAPlaylisterPatch(unittest.TestCase):
    def test_category_options_match_requested_labels_and_order(self):
        self.assertEqual(
            CATEGORY_OPTIONS,
            (
                "All Categories", "Pop", "Anime", "Vocaloid", "Children & Folk",
                "Variety", "Classical", "Game Music", "Namco Original", "Other"
            ),
        )
        self.assertNotIn("Kids", CATEGORY_OPTIONS)
        self.assertFalse(any(label[:1].isdigit() for label in CATEGORY_OPTIONS))

    def test_category_arrange_by_uses_requested_order_not_alphabetical(self):
        pop = {"title": "Z", "category": "Pop", "categories": ["Pop"]}
        anime = {"title": "A", "category": "Anime", "categories": ["Anime"]}
        self.assertLess(catalog_sort_key(pop, "category"), catalog_sort_key(anime, "category"))

    def test_drag_destination_move_uses_final_index(self):
        songs = ["A", "B", "C", "D"]
        self.assertTrue(move_list_item(songs, 0, 2))
        self.assertEqual(songs, ["B", "C", "A", "D"])

    def test_playlist_name_trims_outer_whitespace_only(self):
        self.assertEqual(validate_playlist_name("Playlist "), "Playlist")
        self.assertEqual(validate_playlist_name("  Punk Essentials  "), "Punk Essentials")
        self.assertEqual(validate_playlist_name("\tName\r\n"), "Name")
        self.assertEqual(validate_playlist_name("Name With Spaces"), "Name With Spaces")


if __name__ == "__main__":
    unittest.main()
