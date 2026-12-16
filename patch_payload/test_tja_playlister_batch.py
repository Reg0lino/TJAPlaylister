from __future__ import annotations

import unittest

from tja_playlister_batch import match_batch_titles, normalize_batch_title, parse_batch_titles


def song(title, *, tja_title=None, filename=None, comment="", hash_value="a" * 32, folder="Pack/Song"):
    filename = filename or title
    return {
        "identity": f"identity-{title}-{folder}",
        "hash": hash_value,
        "title": title,
        "tja_title": tja_title or title,
        "tja_titles": [tja_title or title],
        "file_stems": [filename],
        "file_names": [filename + ".tja"],
        "subtitle": "Mapper",
        "song_folder": folder,
        "song_folders": [folder],
        "comment": comment,
        "comments": [comment] if comment else [],
        "genre": "Rock",
        "category": "Other",
        "categories": ["Other"],
        "playlistable": bool(hash_value),
        "duplicate_count": 1,
    }


class TestBatchTextParsing(unittest.TestCase):
    def test_plain_lines_preserve_order_and_punctuation(self):
        parsed = parse_batch_titles("\ufeffOmochi de Mambo -New Chart-\nQuestion!\n\nYOU're our HEROES\n")
        self.assertEqual([row["title"] for row in parsed], [
            "Omochi de Mambo -New Chart-", "Question!", "YOU're our HEROES"
        ])
        self.assertEqual([row["line_number"] for row in parsed], [1, 2, 4])

    def test_optional_prefixes_and_simple_numbered_lists_are_accepted(self):
        parsed = parse_batch_titles("#| Metal Police\n2. Lazy Me\n- Tales of Zestiria Medley")
        self.assertEqual([row["title"] for row in parsed], [
            "Metal Police", "Lazy Me", "Tales of Zestiria Medley"
        ])

    def test_table_separator_lines_are_ignored(self):
        parsed = parse_batch_titles("Song A\n----+------------\nSong B")
        self.assertEqual([row["title"] for row in parsed], ["Song A", "Song B"])


class TestBatchMatching(unittest.TestCase):
    def test_punctuation_and_case_variations_make_an_exact_match(self):
        result = match_batch_titles("YOUre our HEROES", [song("YOU're our HEROES")])[0]
        self.assertEqual(result["status"], "auto")
        self.assertTrue(result["candidates"][0]["selected"])

    def test_filename_and_raw_tja_title_are_searchable(self):
        raw_header = song("Database Display", tja_title="Header Song", filename="Custom Filename")
        by_header = match_batch_titles("Header Song", [raw_header])[0]
        by_filename = match_batch_titles("Custom Filename", [raw_header])[0]
        self.assertEqual(by_header["status"], "auto")
        self.assertEqual(by_header["candidates"][0]["match_label"], "Exact TJA TITLE")
        self.assertEqual(by_filename["candidates"][0]["match_label"], "Exact TJA filename")

    def test_multiple_exact_title_entries_require_review_and_are_not_preselected(self):
        catalog = [song("Metal Police", folder="Pack A"), song("Metal Police", folder="Pack B")]
        result = match_batch_titles("Metal Police", catalog)[0]
        self.assertEqual(result["status"], "review")
        self.assertEqual(len(result["candidates"]), 2)
        self.assertFalse(any(row["selected"] for row in result["candidates"]))

    def test_one_exact_catalog_match_suppresses_version_and_fuzzy_alternatives(self):
        catalog = [song("Metal Police"), song("Metal Police(Ura)"), song("Metal Police v2")]
        result = match_batch_titles("Metal Police", catalog)[0]
        self.assertEqual(result["status"], "auto")
        self.assertEqual(len(result["candidates"]), 1)
        self.assertEqual(result["candidates"][0]["title"], "Metal Police")
        self.assertTrue(result["candidates"][0]["selected"])
        self.assertTrue(result["has_alternative"])

    def test_multiple_exact_matches_show_only_exact_catalog_entries(self):
        catalog = [
            song("Metal Police", folder="Pack A"),
            song("Metal Police", folder="Pack B"),
            song("Metal Police(Ura)", folder="Pack C"),
        ]
        result = match_batch_titles("Metal Police", catalog)[0]
        self.assertEqual(result["status"], "review")
        self.assertEqual(len(result["candidates"]), 2)
        self.assertTrue(all(row["exact"] for row in result["candidates"]))

    def test_exact_hashless_entry_stays_in_review_without_fuzzy_alternatives(self):
        result = match_batch_titles(
            "No Hash Song",
            [song("No Hash Song", hash_value=""), song("No Hash Song(Ura)")],
        )[0]
        self.assertEqual(result["status"], "review")
        self.assertEqual(len(result["candidates"]), 1)
        self.assertFalse(result["candidates"][0]["playlistable"])

    def test_fuzzy_matches_are_unchecked_and_limited_to_three(self):
        catalog = [song("Tales of Zestiria Medley"), song("Tales of Zestiria Battle Medley"),
                   song("Tales of Zestiria Theme"), song("Tales of Zestiria Ending Medley")]
        result = match_batch_titles("Tales of Zestiria Medly", catalog)[0]
        self.assertEqual(result["status"], "review")
        self.assertLessEqual(len(result["candidates"]), 3)
        self.assertFalse(any(row["selected"] for row in result["candidates"]))

    def test_comment_matches_are_review_only_and_hashless_matches_cannot_be_selected(self):
        comment_match = match_batch_titles("Mapper Credit", [song("Unrelated Song", comment="Mapper Credit")])[0]
        self.assertEqual(comment_match["status"], "review")
        self.assertFalse(comment_match["candidates"][0]["selected"])
        hashless = match_batch_titles("No Hash Song", [song("No Hash Song", hash_value="")])[0]
        self.assertEqual(hashless["status"], "review")
        self.assertFalse(hashless["candidates"][0]["selected"])
        self.assertFalse(hashless["candidates"][0]["playlistable"])

    def test_similar_comment_text_is_a_review_candidate_not_an_automatic_match(self):
        result = match_batch_titles(
            "Mapper Cred",
            [song("Unrelated Song", comment="Mapper Credit")],
        )[0]
        self.assertEqual(result["status"], "review")
        self.assertEqual(result["candidates"][0]["match_label"], "TJA comment / artist text")
        self.assertFalse(result["candidates"][0]["selected"])

    def test_unmatched_input_is_retained_as_not_found(self):
        result = match_batch_titles("Definitely Not Installed", [song("Different Song")])[0]
        self.assertEqual(result["status"], "not_found")
        self.assertEqual(result["candidates"], [])

    def test_large_exact_batch_ignores_similar_version_rows(self):
        catalog = []
        titles = [f"Unique Track {index:03d}" for index in range(126)]
        for title in titles:
            catalog.append(song(title, folder=f"Exact/{title}"))
            catalog.append(song(title + " Ura", folder=f"Variants/{title}"))
        results = match_batch_titles("\n".join(titles), catalog)
        self.assertEqual(len(results), 126)
        self.assertTrue(all(result["status"] == "auto" for result in results))
        self.assertTrue(all(len(result["candidates"]) == 1 for result in results))
        self.assertEqual(sum(result["has_alternative"] for result in results), 126)

    def test_unicode_normalization_keeps_japanese_text_comparable(self):
        self.assertEqual(normalize_batch_title("Ｈｅｌｌｏ！"), normalize_batch_title("hello"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
