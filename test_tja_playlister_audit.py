import tempfile
import unittest
from pathlib import Path

from tja_playlister_source_audit import (
    combine_difficulty_hashes,
    iter_song_list_rows,
    parse_tja_header,
    resolve_cached_path,
)


class TestHashConstruction(unittest.TestCase):
    def test_combines_difficulty_hashes_in_order_and_skips_empty_values(self):
        self.assertEqual(
            combine_difficulty_hashes(["a" * 32, "", None, "b" * 32, "c" * 32]),
            "a" * 32 + "b" * 32 + "c" * 32,
        )


class TestTjaHeaderParser(unittest.TestCase):
    def test_reads_metadata_and_stops_before_chart_data(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "sample.tja"
            path.write_text(
                "TITLE:Sample Song\n"
                "SUBTITLE:--Sample Artist\n"
                "GENRE:Game Music\n"
                "COURSE:Oni\n"
                "LEVEL:8\n"
                "#START\n"
                "1111,0000,\n"
                "TITLE:This must not replace the title\n",
                encoding="utf-8",
            )
            result = parse_tja_header(path)

        self.assertEqual(result["title"], "Sample Song")
        self.assertEqual(result["subtitle"], "Sample Artist")
        self.assertEqual(result["subtitle_raw"], "--Sample Artist")
        self.assertEqual(result["genre"], "Game Music")
        self.assertEqual(result["courses"], [{"course": "Oni", "level": "8"}])

    def test_strips_yataidon_full_display_prefix(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "sample.tja"
            path.write_text("TITLE:Song\nSUBTITLE:++Artist\n#START\n", encoding="utf-8")
            result = parse_tja_header(path)
        self.assertEqual(result["subtitle"], "Artist")

    def test_reads_cp932_when_utf8_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "sample.tja"
            path.write_bytes("TITLE:テスト曲\nGENRE:ゲームミュージック\n#START\n".encode("cp932"))
            result = parse_tja_header(path)
        self.assertEqual(result["title"], "テスト曲")
        self.assertEqual(result["encoding"], "cp932")


class TestEseSongLists(unittest.TestCase):
    def test_reads_three_columns_and_preserves_empty_trailing_subtitle(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            list_path = root / "Arcade" / "01 Game" / "song_list.txt"
            list_path.parent.mkdir(parents=True)
            list_path.write_text(
                "abc123|Song One|Artist One\n"
                "def456|Song Two|\n",
                encoding="utf-8",
            )
            rows = list(iter_song_list_rows(root))

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["hash"], "abc123")
        self.assertEqual(rows[0]["subtitle"], "Artist One")
        self.assertEqual(rows[1]["hash"], "def456")
        self.assertEqual(rows[1]["subtitle"], "")
        self.assertEqual(
            rows[1]["list_relative"].replace("\\", "/"),
            "Arcade/01 Game/song_list.txt",
        )

    def test_reports_malformed_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            root.mkdir(exist_ok=True)
            (root / "song_list.txt").write_text("missing|third-column\n", encoding="utf-8")
            rows = list(iter_song_list_rows(root))
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["_invalid"])


class TestCachedPathResolution(unittest.TestCase):
    def test_resolves_install_relative_path_from_yataidon_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            yataidon_root = root / "YataiDON"
            songs_root = yataidon_root / "Songs"
            db_path = yataidon_root / "scores.db"
            expected = songs_root / "folder" / "sample.tja"
            expected.parent.mkdir(parents=True)
            expected.write_text("TITLE:Sample\n", encoding="utf-8")
            db_path.touch()
            raw = str(expected.relative_to(yataidon_root))

            self.assertEqual(
                resolve_cached_path(raw, yataidon_root, songs_root, db_path),
                expected,
            )

    def test_resolves_path_relative_to_songs_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            yataidon_root = root / "YataiDON"
            songs_root = yataidon_root / "Songs"
            db_path = yataidon_root / "scores.db"
            expected = songs_root / "folder" / "sample.tja"
            expected.parent.mkdir(parents=True)
            expected.write_text("TITLE:Sample\n", encoding="utf-8")
            db_path.touch()
            raw = str(expected.relative_to(songs_root))

            self.assertEqual(
                resolve_cached_path(raw, yataidon_root, songs_root, db_path),
                expected,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
