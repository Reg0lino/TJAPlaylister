from __future__ import annotations

import unittest

from tja_playlister_batch import match_batch_titles, parse_batch_titles


def song(title, *, artist="", tja_title=None, filename=None, folder="Pack/Song", hash_value="a" * 32):
    filename = filename or title
    return {
        "identity": f"{title}|{artist}|{folder}",
        "hash": hash_value,
        "title": title,
        "tja_title": tja_title or title,
        "tja_titles": [tja_title or title],
        "file_stems": [filename],
        "file_names": [filename + ".tja"],
        "subtitle": artist,
        "artist_candidate": artist,
        "comment": "",
        "comments": [],
        "genre": "Rock",
        "category": "Other",
        "categories": ["Other"],
        "playlistable": bool(hash_value),
        "duplicate_count": 1,
        "song_folder": folder,
        "song_folders": [folder],
    }


class SmartBatchParsingTests(unittest.TestCase):
    def test_ai_bullets_numbering_quotes_and_indentation(self):
        source = """Here are a few recommendations:

          1. **Ado — Usseewa**
             - Artist: Ado
             - YOASOBI — Idol (nested song)
          2) *T.M.Revolution* - *Meteor*
        > • BABYMETAL — Road of Resistance
        ▪ YOASOBI — Idol
        """
        parsed = parse_batch_titles(source)
        self.assertEqual(
            [item["title"] for item in parsed],
            ["Ado — Usseewa", "YOASOBI — Idol (nested song)", "T.M.Revolution - Meteor", "BABYMETAL — Road of Resistance", "YOASOBI — Idol"],
        )
        self.assertTrue(parsed[0]["title_artist_options"])

    def test_markdown_table_extracts_song_and_artist_columns(self):
        source = """| Rank | Artist | Song | BPM |
|---:|---|---|---:|
| 1 | Ado | Usseewa | 180 |
| 2 | LiSA | Gurenge | 135 |
"""
        parsed = parse_batch_titles(source)
        self.assertEqual([item["title"] for item in parsed], ["Usseewa — Ado", "Gurenge — LiSA"])
        self.assertEqual([item["artist"] for item in parsed], ["Ado", "LiSA"])
        matched = match_batch_titles(source, [song("Usseewa", artist="Ado"), song("Gurenge", artist="LiSA")])
        self.assertEqual([item["status"] for item in matched], ["auto", "auto"])
        self.assertEqual([item["candidates"][0]["match_label"] for item in matched], [
            "Exact title + artist", "Exact title + artist",
        ])

    def test_explanatory_recommendation_bullets_are_ignored(self):
        parsed = parse_batch_titles("- Song A\n  - A high-energy recommendation for warmups\n- Song B")
        self.assertEqual([item["title"] for item in parsed], ["Song A", "Song B"])

    def test_common_metadata_and_prose_headers_are_ignored(self):
        source = """Top 10 Songs
1. Usseewa
   Artist: Ado
   Genre: J-Pop
   https://example.com/list
2. Gurenge
"""
        parsed = parse_batch_titles(source)
        self.assertEqual([item["title"] for item in parsed], ["Usseewa", "Gurenge"])

    def test_plain_text_and_legacy_numbered_list_remain_supported(self):
        parsed = parse_batch_titles("#| Metal Police\n2. Lazy Me\n- Tales of Zestiria Medley\n----+------------")
        self.assertEqual([item["title"] for item in parsed], ["Metal Police", "Lazy Me", "Tales of Zestiria Medley"])


class SmartBatchMatchingTests(unittest.TestCase):
    def test_artist_title_in_either_order_matches_catalog(self):
        catalog = [song("Usseewa", artist="Ado")]
        for query in ("Ado — Usseewa", "Usseewa — Ado", "Usseewa (Ado)", "Usseewa by Ado"):
            result = match_batch_titles(query, catalog)[0]
            self.assertEqual(result["status"], "auto", query)
            self.assertTrue(result["candidates"][0]["selected"], query)
            self.assertEqual(result["candidates"][0]["match_label"], "Exact title + artist")

    def test_unique_exact_is_preselected_even_when_fuzzy_alternatives_exist(self):
        catalog = [song("Metal Police"), song("Metal Polices"), song("Metal Policeman")]
        result = match_batch_titles("Metal Police", catalog)[0]
        self.assertEqual(result["status"], "review")
        self.assertEqual(result["exact_count"], 1)
        self.assertGreaterEqual(len(result["candidates"]), 2)
        exact = [item for item in result["candidates"] if item["exact"]]
        self.assertEqual(len(exact), 1)
        self.assertTrue(exact[0]["selected"])
        self.assertFalse(any(item["selected"] for item in result["candidates"] if not item["exact"]))

    def test_artist_disambiguates_duplicate_titles(self):
        catalog = [song("Meteor", artist="T.M.Revolution", folder="A"), song("Meteor", artist="Another Artist", folder="B")]
        result = match_batch_titles("T.M.Revolution — Meteor", catalog)[0]
        self.assertEqual(result["status"], "review")
        self.assertEqual(result["exact_count"], 1)
        self.assertEqual(result["candidates"][0]["subtitle"], "T.M.Revolution")
        self.assertTrue(result["candidates"][0]["selected"])
        self.assertTrue(any("artist differs" in item["match_label"] for item in result["candidates"]))

    def test_artist_conflict_does_not_auto_select(self):
        result = match_batch_titles("Wrong Artist — Usseewa", [song("Usseewa", artist="Ado")])[0]
        self.assertEqual(result["status"], "review")
        self.assertFalse(result["candidates"][0]["selected"])
        self.assertIn("artist differs", result["candidates"][0]["match_label"])

    def test_two_exact_catalog_entries_remain_ambiguous(self):
        result = match_batch_titles("Metal Police", [song("Metal Police", folder="A"), song("Metal Police", folder="B")])[0]
        self.assertEqual(result["status"], "review")
        self.assertEqual(result["exact_count"], 2)
        self.assertFalse(any(item["selected"] for item in result["candidates"]))

    def test_title_only_exact_match_still_works(self):
        result = match_batch_titles("Gurenge", [song("Gurenge", artist="LiSA")])[0]
        self.assertEqual(result["status"], "auto")
        self.assertTrue(result["candidates"][0]["selected"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
